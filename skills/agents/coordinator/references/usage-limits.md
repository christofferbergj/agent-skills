# Usage limits

A **usage limit** stops every thread on one provider instance, one of the user's accounts, until the reset time its notice names, as in `You've hit your 5-hour limit · resets 3pm`. The limited instance is the `providerInstanceId` of the run that ended on the notice, which `t3_thread_read` lists. A limit on this thread's own instance stops you too, so you next wake once the user moves this thread to another instance or the limit resets.

Record each limit notice with `scripts/project.py <folder> learn "<instance>: usage limit notice at <time>"`, with the time the stopped run ended in ISO 8601, as `t3_thread_read` gives it. Pass every notice from the last seven days to `scripts/instances.py` as `--held <instance>=<time>`.

## Pick an instance

The project's **home** is the instance a standing rule names, which keeps it across phases and across a move of this thread. When no rule names one, append it: the instance the project's first worker ran on, or this thread's instance when no worker has run yet.

Before every launch, every later task SKILL.md's Slots rule names, and every resend below, run `scripts/instances.py`. Pass `--home <home>`; `--listed` with each instance `orchestrator_capabilities` lists with `canRunChildTask: true` and no standing rule bars from the project, as `<id>=<driverKind>`; a `--model <driverKind>=<model>` for each vendor, naming the model a task there would run, as the next paragraph gives; `--order` with a standing rule's order when one gives it; the `--held` notices; and `--unread` for a worker on another machine, whose accounts T3 here doesn't read. Its `--help` gives the order and each state. When it exits 2, show the user its message and wait for their answer before the launch. A launch takes its `pick`. A send stays on the thread's instance only when the script's `order` lists that instance as `free` or `unknown`, and otherwise moves the thread as below. Moving work along the order needs no call. The reading answers whether an account has usage, so start no thread to test one. So work returns to the home once its limit resets.

Pass the instance as the target's `providerInstanceId`. On an instance of this thread's vendor a worker keeps the model and effort its role resolved, or this thread's own model when the role names none. On the other vendor it takes the model and effort a standing rule names, or else the first model listed for that vendor's first instance in the order, at the same effort, so each vendor runs the one model its `--model` names.

## Move a thread

Move a worker whose run ended on a limit, or whose next task can't stay on its instance, to the script's `pick` with `t3_thread_configure`, unless it is already on it. Then send the task with `t3_thread_send` in full, with its inputs and decisions and what the branch already holds, since T3 hands a new instance only a summary of the thread. A resend after a limit takes a slot like any later task (SKILL.md step 3) and leaves the worker's retry count as it was.

## When no instance is free

When `pick` is null, no account can take a task until a reset, so the accounts are a shared resource (SKILL.md step 3). Leave a unit that hasn't started `queued`, and set a stopped worker `waiting` on the script's `nextReset`. Keep a `once` timer for that time, as SKILL.md's timer describes, recorded under Listening as `Reset`, until an instance is free. Then delete it, set that line to none, and launch or resend what waited.

**Complete when:** every notice is recorded with its time, and every launch and task-starting send ran on an instance that an `instances.py` run made just before it allowed, or waits behind the `Reset` timer as `queued` or `waiting`.
