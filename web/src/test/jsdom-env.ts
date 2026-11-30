import { builtinEnvironments, type Environment } from "vitest/environments";

// The jsdom test environment, made to work on current Node (2026-11-29).
//
// Node 24's fetch checks that a Request's signal is Node's own AbortSignal. The jsdom environment replaces the global
// AbortController with jsdom's, so `new Request(url, { signal })` (react-router does it on every navigation) threw
// "Expected signal to be an instance of AbortSignal" and 22 page tests failed. Node 22 did not check, so CI on
// Node 20 never showed it. Page code keeps jsdom's classes; Request is taught to accept their signals.
const jsdom = builtinEnvironments.jsdom;

const env: Environment = {
  name: "jsdom-node-fetch",
  transformMode: "web",
  async setup(global, options) {
    const NodeAbortController = global.AbortController as typeof AbortController;
    const NodeAbortSignal = global.AbortSignal as typeof AbortSignal;
    const NodeRequest = global.Request as typeof Request;
    const inner = await jsdom.setup(global, options);

    const isNodeSignal = (s: unknown): boolean => s instanceof NodeAbortSignal;
    if (global.AbortSignal !== NodeAbortSignal && NodeRequest) {
      global.Request = class Request extends NodeRequest {
        constructor(input: RequestInfo | URL, init?: RequestInit) {
          const signal = init?.signal;
          if (signal && !isNodeSignal(signal)) {
            const follower = new NodeAbortController();
            if (signal.aborted) follower.abort(signal.reason);
            else signal.addEventListener("abort", () => follower.abort(signal.reason), { once: true });
            init = { ...init, signal: follower.signal };
          }
          super(input, init);
        }
      };
    }

    return {
      teardown(g) {
        g.Request = NodeRequest;
        return inner.teardown(g);
      },
    };
  },
};

export default env;
