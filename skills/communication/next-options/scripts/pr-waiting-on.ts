/**
 * Says what a PR's merge waits on, so an agent watching a PR merges it once CI is green, and hands
 * it back when only a person can move it, instead of waiting for a status that never finishes.
 *
 * usage: node pr-waiting-on.ts <PR number or URL> [--repo owner/name]
 *
 * Every check run on the PR's head must pass, whether or not the repository requires it. A check
 * skipped while the PR was a draft is still running until the ready PR runs it, when the repository
 * requires it or GitHub Actions runs it, and so is a required check with no run yet. A merged PR
 * reads `ready`.
 *
 * Prints one line per unfinished item, then a last `verdict:` line:
 *   person   something waits on a person; hand the PR back (exit 2). A review a GitHub App owes
 *            reads `person` too, since GitHub doesn't say whether the App will approve; the
 *            calling skill decides
 *   threads  address the unresolved review threads (exit 1)
 *   failed   a check failed; fix it or report it (exit 1)
 *   running  a check is still running; keep the watch (exit 0)
 *   ready    CI is green, all review threads are resolved and nobody needs to act (exit 0)
 * `info` lines are items the repository doesn't require that may never finish: a pending commit
 * status from an outside service, such as a visual-test service stopped by its billing plan, or a
 * check from outside GitHub Actions skipped on the draft, which may run only on request. They never
 * change the verdict.
 * `required: unknown` means neither branch rules nor checks show a required check. Pending statuses
 * and draft skips still block, but a finished workflow can replace a skipped matrix placeholder.
 */
import { execFileSync } from "node:child_process";

const BLOCKERS = ["person", "threads", "failed", "running"] as const;
export type Verdict = (typeof BLOCKERS)[number] | "ready";
export type Item = {
  kind: Exclude<Verdict, "ready"> | "info";
  name: string;
  detail: string;
  url?: string;
  /** Whether this item can explain GitHub's BLOCKED merge state. */
  required: boolean;
};

export type CheckRun = {
  __typename: "CheckRun";
  /** Grows with each run GitHub creates, so it orders reruns even before they start. */
  databaseId: number;
  name: string;
  status: string;
  conclusion: string | null;
  startedAt: string | null;
  detailsUrl?: string | null;
  isRequired: boolean;
  /** The Actions workflow that created the run, when one did; two workflows may share a name. */
  workflow?: string | null;
  workflowId?: number | null;
  /** The event that triggered that workflow run, such as `pull_request` or `push`. */
  event?: string | null;
  /** The run's check suite, one per workflow run; it completes once all its jobs have. */
  suite?: { id: number; status: string; createdAt?: string } | null;
};
export type StatusContext = {
  __typename: "StatusContext";
  context: string;
  state: string;
  description: string | null;
  targetUrl?: string | null;
  isRequired: boolean;
};
export type Pr = {
  /** OPEN, MERGED or CLOSED. */
  state: string;
  isDraft: boolean;
  reviewDecision: string | null;
  /** People or teams asked to review who haven't yet; bots are left out. */
  pendingReviewers: string[];
  /** One link per unresolved review thread, or null when its first comment is unavailable. */
  unresolvedThreads: (string | null)[];
  mergeStateStatus: string;
  /** Checks on the head beyond the ones fetched, which the script can't judge. */
  unseenChecks: number;
  /** When the PR last left draft; checks that started earlier ran on the draft. */
  readyAt: string | null;
  /** Check names the base branch's protection or rulesets require, when the token can read them. */
  requiredNames: string[];
  checks: (CheckRun | StatusContext)[];
};

// Statuses whose text says a person must act, such as Chromatic's "4 changes must be accepted as
// baselines" or a service waiting for a review or an approval.
const PERSON_STATUS =
  /must be (accepted|reviewed|approved)|waiting for (a )?(review|approval)|requires? (a )?(review|approval)/i;
const FAILED_CONCLUSIONS = new Set(["FAILURE", "TIMED_OUT", "STARTUP_FAILURE", "CANCELLED"]);
const MERGE_STATE_ITEMS: Record<string, Omit<Item, "name" | "required">> = {
  DIRTY: { kind: "person", detail: "conflicts with the base branch; rebase needed" },
  BEHIND: { kind: "person", detail: "behind the base branch, which this repository requires" },
  BLOCKED: { kind: "person", detail: "blocked by a repository rule" },
  UNKNOWN: { kind: "running", detail: "GitHub is still computing whether it can merge" },
};

type Judgement = Omit<Item, "name" | "required">;

/**
 * Only a check's newest run counts; reruns and the ready run replace the draft run. A job is the
 * same check only within one workflow and event, since two workflows may both name a job `test`.
 */
function newestRuns(runs: CheckRun[]): CheckRun[] {
  const byKey = new Map<string, CheckRun>();
  for (const run of runs) {
    const key = JSON.stringify([
      run.workflowId ?? run.workflow ?? null,
      run.event ?? null,
      run.name,
    ]);
    const seen = byKey.get(key);
    if (!seen || run.databaseId > seen.databaseId) byKey.set(key, run);
  }
  return [...byKey.values()];
}

/**
 * A job that `needs:` another has no check run until that job finishes, so an unfinished check
 * suite may hold jobs nobody can see yet. Each such suite is still running.
 */
function unfinishedSuites(runs: CheckRun[]): Item[] {
  const suites = new Map<number, CheckRun[]>();
  for (const run of runs) {
    if (!run.suite || run.suite.status === "COMPLETED") continue;
    suites.set(run.suite.id, [...(suites.get(run.suite.id) ?? []), run]);
  }
  return [...suites.values()].map((suiteRuns) => ({
    kind: "running",
    name: suiteRuns[0]!.workflow ?? suiteRuns[0]!.name,
    detail: "still running; jobs that wait on others may not have started",
    required: false,
  }));
}

/**
 * A matrix job skipped on the draft keeps its unexpanded name, such as `E2E (${{ matrix.label }})`,
 * so no later run shares it. Its expanded jobs from the same workflow and event, such as `E2E (chromium)`,
 * replace it once one has started since the PR left draft.
 */
function expandedSince(run: CheckRun, sinceReady: CheckRun[]): boolean {
  const parts = run.name.split(/\$\{\{.*?\}\}/);
  if (parts.length < 2 || !run.workflow || parts.join("").trim() === "") return false;
  const escape = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const expanded = new RegExp(`^${parts.map(escape).join(".+")}$`);
  return sinceReady.some(
    (later) =>
      (later.workflowId ?? later.workflow) === (run.workflowId ?? run.workflow) &&
      later.event === run.event &&
      later.name !== run.name &&
      expanded.test(later.name),
  );
}

/**
 * GitHub can display a skipped `${{ matrix.name }}` as just `matrix.name`. No fixed text
 * identifies its expanded jobs. Wait for the same workflow to finish in a new run created
 * after readiness. A late job from the draft can start after readiness too. If the repository
 * explicitly requires the placeholder name, workflow completion alone cannot satisfy it.
 */
function finishedMatrixWorkflow(run: CheckRun, sinceReady: CheckRun[], readyAt: string): boolean {
  if (!run.workflowId || run.conclusion !== "SKIPPED") return false;
  if (!/^(?:matrix\.[\w-]+|\$\{\{\s*matrix\.[\w-]+\s*\}\})$/.test(run.name)) return false;
  return sinceReady.some(
    (later) =>
      later.workflowId === run.workflowId &&
      later.event === run.event &&
      later.suite?.status === "COMPLETED" &&
      later.suite.id !== run.suite?.id &&
      (later.suite.createdAt ?? "") >= readyAt &&
      later.conclusion === "SUCCESS",
  );
}

/**
 * What the run waits on, or `null` when it passed. `draftSkipPending` says a skip on the draft
 * still stands in for a run the ready PR hasn't started; `counts` says the merge waits for that run.
 */
function judgeRun(run: CheckRun, draftSkipPending: boolean, counts: boolean): Judgement | null {
  const url = run.detailsUrl ?? undefined;
  if (run.status === "WAITING" || run.conclusion === "ACTION_REQUIRED") {
    return { kind: "person", detail: "waits for an approval", url };
  }
  if (run.status !== "COMPLETED") return { kind: "running", detail: run.status.toLowerCase(), url };
  if (FAILED_CONCLUSIONS.has(run.conclusion ?? "")) {
    return { kind: "failed", detail: (run.conclusion ?? "").toLowerCase(), url };
  }
  const skipped = run.conclusion === "SKIPPED" || run.conclusion === "NEUTRAL";
  if (skipped && draftSkipPending) {
    // GitHub creates an Actions job's ready run a while after the PR leaves draft, so its draft skip
    // waits even when nothing requires it. Another app's check, such as Blacksmith's Proof, may run
    // only on request; a ready run that does start replaces the skip in newestRuns.
    const actionsJob = Boolean(run.workflow || run.workflowId);
    if (counts || actionsJob) {
      return { kind: "running", detail: "skipped on the draft; waiting for the ready run", url };
    }
    return { kind: "info", detail: "skipped on the draft and not required; may never run", url };
  }
  return null;
}

/** A status nobody requires that is only pending becomes `info`, since it may never finish. */
function judgeStatus(status: StatusContext, counts: boolean): Judgement | null {
  const detail = status.description ?? status.state.toLowerCase();
  const url = status.targetUrl ?? undefined;
  if (status.state === "PENDING" || status.state === "EXPECTED") {
    if (PERSON_STATUS.test(detail)) return { kind: "person", detail, url };
    return { kind: counts ? "running" : "info", detail, url };
  }
  if (status.state === "FAILURE" || status.state === "ERROR") {
    return { kind: "failed", detail, url };
  }
  return null;
}

/** Whether the base branch or any check shows a required check. */
export function requiredKnown(pr: Pr): boolean {
  return pr.requiredNames.length > 0 || pr.checks.some((check) => check.isRequired);
}

function checkName(check: CheckRun | StatusContext): string {
  return check.__typename === "CheckRun" ? check.name : check.context;
}

/** The PR's unfinished items, each labelled with who it waits on. */
export function waitingOn(pr: Pr): Item[] {
  if (pr.state === "MERGED") return [];
  if (pr.state === "CLOSED") {
    return [{ kind: "person", name: "state", detail: "the PR is closed", required: true }];
  }

  const items: Item[] = [];
  if (pr.isDraft) {
    items.push({ kind: "person", name: "draft", detail: "the PR is a draft", required: true });
  }
  if (pr.reviewDecision === "REVIEW_REQUIRED" || pr.reviewDecision === "CHANGES_REQUESTED") {
    const detail = pr.reviewDecision.toLowerCase();
    items.push({ kind: "person", name: "review", detail, required: true });
  }
  for (const reviewer of pr.pendingReviewers) {
    items.push({
      kind: "person",
      name: "review",
      detail: `requested from ${reviewer}`,
      required: true,
    });
  }
  for (const url of pr.unresolvedThreads) {
    items.push({
      kind: "threads",
      name: "review",
      detail: "unresolved thread",
      url: url ?? undefined,
      required: true,
    });
  }
  if (pr.unseenChecks > 0) {
    const detail = `${pr.unseenChecks} more checks than the script reads; check them by hand`;
    items.push({ kind: "person", name: "checks", detail, required: true });
  }

  const known = requiredKnown(pr);
  const required = (check: CheckRun | StatusContext) =>
    check.isRequired || pr.requiredNames.includes(checkName(check));
  const runs = pr.checks.filter((check) => check.__typename === "CheckRun");
  const readyAt = pr.readyAt;
  const sinceReady = runs.filter(
    (run) => readyAt !== null && (run.startedAt === null || run.startedAt >= readyAt),
  );

  for (const run of newestRuns(runs)) {
    const ranOnDraft = readyAt !== null && (run.startedAt ?? "") < readyAt;
    const isRequired = required(run);
    const draftSkipPending =
      ranOnDraft &&
      !expandedSince(run, sinceReady) &&
      (isRequired || !finishedMatrixWorkflow(run, sinceReady, readyAt));
    const item = judgeRun(run, draftSkipPending, isRequired || !known);
    // GitHub counts a skipped required check as passed, so it won't wait for the ready run.
    const waitedFor = isRequired && !(draftSkipPending && run.status === "COMPLETED");
    if (item) items.push({ ...item, name: run.name, required: waitedFor });
  }
  for (const status of pr.checks.filter((check) => check.__typename === "StatusContext")) {
    const item = judgeStatus(status, required(status) || !known);
    if (item) items.push({ ...item, name: status.context, required: required(status) });
  }

  items.push(...unfinishedSuites(runs));

  const reported = new Set(pr.checks.map(checkName));
  for (const name of pr.requiredNames) {
    if (!reported.has(name)) {
      items.push({ kind: "running", name, detail: "required; no run yet", required: true });
    }
  }

  const explained = items.some((item) => item.kind !== "info" && item.required);
  const mergeState = MERGE_STATE_ITEMS[pr.mergeStateStatus];
  if (mergeState && !(pr.mergeStateStatus === "BLOCKED" && explained)) {
    items.push({ ...mergeState, name: "merge state", required: true });
  }

  return items;
}

/** Person first, since a failure or a running check can wait while the user acts. */
export function verdictOf(items: Item[]): Verdict {
  return BLOCKERS.find((kind) => items.some((item) => item.kind === kind)) ?? "ready";
}

const PR_FIELDS = `
  state isDraft mergeStateStatus reviewDecision
  reviewRequests(first:50){nodes{requestedReviewer{__typename ... on User{login} ... on Team{slug}}}}
  baseRef{branchProtectionRule{requiredStatusCheckContexts}
    rules(first:50){nodes{parameters{... on RequiredStatusChecksParameters{requiredStatusChecks{context}}}}}}
  timelineItems(itemTypes:[READY_FOR_REVIEW_EVENT],last:1){nodes{... on ReadyForReviewEvent{createdAt}}}
  commits(last:1){nodes{commit{statusCheckRollup{contexts(first:100){totalCount nodes{__typename
    ... on CheckRun{databaseId name status conclusion startedAt detailsUrl isRequired(pullRequestNumber:$n)
      checkSuite{databaseId status workflowRun{createdAt event workflow{databaseId name}}}}
    ... on StatusContext{context state description targetUrl isRequired(pullRequestNumber:$n)}}}}}}}`;

type ResponseCheck =
  | (Omit<CheckRun, "workflow"> & {
      checkSuite?: {
        databaseId: number;
        status: string;
        workflowRun: {
          createdAt: string;
          event: string;
          workflow: { databaseId: number; name: string };
        } | null;
      } | null;
    })
  | StatusContext;

type ThreadPage = {
  nodes: { isResolved: boolean; comments: { nodes: { url: string }[] } }[];
  pageInfo: { hasNextPage: boolean; endCursor: string | null };
};

type Response = {
  data: {
    repository: {
      pullRequest: {
        baseRef: {
          branchProtectionRule: { requiredStatusCheckContexts: string[] } | null;
          rules: {
            nodes: { parameters: { requiredStatusChecks?: { context: string }[] } | null }[];
          };
        } | null;
        state: string;
        isDraft: boolean;
        mergeStateStatus: string;
        reviewDecision: string | null;
        reviewThreads: ThreadPage;
        reviewRequests: {
          nodes: {
            requestedReviewer: { __typename: string; login?: string; slug?: string } | null;
          }[];
        };
        timelineItems: { nodes: { createdAt: string }[] };
        commits: {
          nodes: {
            commit: {
              statusCheckRollup: {
                contexts: { totalCount: number; nodes: ResponseCheck[] };
              } | null;
            };
          }[];
        };
      };
    };
  };
};

type NextPage = (cursor: string) => ThreadPage;

function readUnresolvedThreads(page: ThreadPage, nextPage?: NextPage): Pr["unresolvedThreads"] {
  const unresolvedThreads: Pr["unresolvedThreads"] = [];
  const cursors = new Set<string>();
  for (;;) {
    if (!Array.isArray(page?.nodes) || typeof page.pageInfo?.hasNextPage !== "boolean") {
      throw new Error("Missing review thread page");
    }
    for (const thread of page.nodes) {
      if (typeof thread?.isResolved !== "boolean") throw new Error("Missing thread resolution");
      if (!thread.isResolved) {
        const url = thread.comments?.nodes?.[0]?.url;
        unresolvedThreads.push(typeof url === "string" ? url : null);
      }
    }
    const { hasNextPage, endCursor } = page.pageInfo;
    if (!hasNextPage) return unresolvedThreads;
    if (!nextPage || typeof endCursor !== "string" || !endCursor || cursors.has(endCursor)) {
      throw new Error("Cannot advance to the next review thread page");
    }
    cursors.add(endCursor);
    page = nextPage(endCursor);
  }
}

export function parsePr(response: Response, nextPage?: NextPage): Pr {
  const pr = response.data.repository.pullRequest;
  const fromRules = (pr.baseRef?.rules.nodes ?? []).flatMap(
    (rule) => rule.parameters?.requiredStatusChecks?.map((check) => check.context) ?? [],
  );
  const fromProtection = pr.baseRef?.branchProtectionRule?.requiredStatusCheckContexts ?? [];
  const contexts = pr.commits.nodes[0]?.commit.statusCheckRollup?.contexts;
  const nodes = contexts?.nodes ?? [];
  const pendingReviewers = pr.reviewRequests.nodes.flatMap(({ requestedReviewer: who }) =>
    who?.__typename === "User" || who?.__typename === "Team" ? [who.login ?? who.slug ?? ""] : [],
  );
  return {
    state: pr.state,
    isDraft: pr.isDraft,
    reviewDecision: pr.reviewDecision,
    pendingReviewers,
    unresolvedThreads:
      pr.state === "MERGED" || pr.state === "CLOSED"
        ? []
        : readUnresolvedThreads(pr.reviewThreads, nextPage),
    mergeStateStatus: pr.mergeStateStatus,
    unseenChecks: (contexts?.totalCount ?? 0) - nodes.length,
    readyAt: pr.timelineItems.nodes.at(-1)?.createdAt ?? null,
    requiredNames: [...new Set([...fromProtection, ...fromRules])],
    checks: nodes.map((node) => {
      if (node.__typename !== "CheckRun") return node;
      const { checkSuite, ...run } = node;
      return {
        ...run,
        workflow: checkSuite?.workflowRun?.workflow.name ?? null,
        workflowId: checkSuite?.workflowRun?.workflow.databaseId ?? null,
        event: checkSuite?.workflowRun?.event ?? null,
        suite: checkSuite
          ? {
              id: checkSuite.databaseId,
              status: checkSuite.status,
              createdAt: checkSuite.workflowRun?.createdAt,
            }
          : null,
      };
    }),
  };
}

function gh(args: string[]): string {
  return execFileSync("gh", args, { encoding: "utf8", stdio: ["ignore", "pipe", "inherit"] });
}

/** The repository and PR number from a PR URL, `--repo`, or the current checkout. */
function resolveTarget(target: string, repo: string | undefined): [string, string, number] {
  const url = target.match(/github\.com\/([^/]+)\/([^/]+)\/pull\/(\d+)/);
  if (url) return [url[1]!, url[2]!, Number(url[3])];
  const nameWithOwner =
    repo ?? gh(["repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"]).trim();
  const [owner, name] = nameWithOwner.split("/");
  return [owner!, name!, Number(target)];
}

function main(): void {
  const [target, ...rest] = process.argv.slice(2);
  if (!target) {
    console.error("usage: node pr-waiting-on.ts <PR number or URL> [--repo owner/name]");
    process.exit(64);
  }
  const repo = rest[0] === "--repo" ? rest[1] : undefined;
  const [owner, name, number] = resolveTarget(target, repo);

  const variables = ["-f", `owner=${owner}`, "-f", `name=${name}`, "-F", `n=${number}`];
  function query(after?: string): string {
    const document = `query($owner:String!,$name:String!,$n:Int!,$after:String){
      repository(owner:$owner,name:$name){pullRequest(number:$n){
        ${after ? "" : PR_FIELDS}
        reviewThreads(first:100,after:$after){
          nodes{isResolved comments(first:1){nodes{url}}}
          pageInfo{endCursor hasNextPage}
        }
      }}
    }`;
    const cursor = after ? ["-f", `after=${after}`] : [];
    return gh(["api", "graphql", "-f", `query=${document}`, ...variables, ...cursor]);
  }
  const response: Response = JSON.parse(query());
  const pr = parsePr(
    response,
    (cursor) => JSON.parse(query(cursor)).data.repository.pullRequest.reviewThreads,
  );

  const items = waitingOn(pr);
  for (const item of items) {
    console.log([item.kind, item.name, item.detail, item.url].filter(Boolean).join("\t"));
  }
  if (!requiredKnown(pr)) console.log("required: unknown");
  const verdict = verdictOf(items);
  console.log(`verdict: ${verdict}`);
  const exitCodes: Record<Verdict, number> = {
    person: 2,
    threads: 1,
    failed: 1,
    running: 0,
    ready: 0,
  };
  process.exitCode = exitCodes[verdict];
}

if (import.meta.main) main();
