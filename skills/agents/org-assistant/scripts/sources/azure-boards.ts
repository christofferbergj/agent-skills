import { Executor, SourceError, read } from "../calls.ts";
import { type Infer, array, count, object, record, refine, string, withDefault } from "../parse.ts";
import type { BoardsSource } from "../profile.ts";
import type { Adapter } from "./index.ts";

const QUERY = 'tools["azure-devops"].workItems.queryByWiql';
const LIMIT = 250;
const id = refine(
  count,
  (v): v is number => v > 0 && Number.isSafeInteger(v),
  "expected a positive work item id",
);
const section = object({
  scope: string,
  ids: array(id),
  assignments: withDefault(record(string), {}),
});

export const boardsPrefix = (source: BoardsSource) =>
  `azure:${encodeURIComponent(source.organization)}/${encodeURIComponent(source.project)}#`;

export const boards: Adapter<BoardsSource, Infer<typeof section>> = {
  section,
  scan(source, window, ctx) {
    const { organization, project } = source;
    const states = [...new Set(source.active_states)].sort();
    const scope = JSON.stringify([organization, project, source.account, states]);
    const wiql = `SELECT [System.Id] FROM WorkItems WHERE [System.TeamProject] = @project AND [System.AssignedTo] = @Me AND [System.State] IN (${states.map((s) => `'${s}'`).join(", ")}) ORDER BY [System.Id]`;
    const [result] = new Executor(source, [QUERY]).call([
      { path: QUERY, input: { organization, project, wiql, top: LIMIT + 1 } },
    ]);
    const { workItems } = read(object({ workItems: array(object({ id })) }), result, QUERY);
    if (workItems.length > LIMIT)
      throw new SourceError(`assigned work items exceed ${LIMIT}; keeping last complete scan`);
    const ids = [...new Set(workItems.map((item) => item.id))];
    const previous = window.kind === "resume" && window.prev.scope === scope ? window.prev : null;
    const prefix = boardsPrefix(source);
    const assignments: Record<string, string> = {};
    const changes = [];
    for (const id of ids) {
      const ref = prefix + id;
      const retained = previous?.assignments[ref];
      if (retained) assignments[ref] = retained;
      else if (previous && !previous.ids.includes(id)) {
        const assignment = ctx.change("boards.assigned", {
          ref,
          at: ctx.now.toISOString(),
          detail: {},
        });
        assignments[ref] = assignment.id;
        changes.push(assignment);
      }
    }
    return {
      section: { scope, ids, assignments },
      changes,
      still: (item) => assignments[item.ref] === item.id,
    };
  },
};
