// Small lookup tables shared by several pages.
export const ROUTING_TEXT = {
  auto_route: "Auto-route (90%+ sure)",
  agent_confirm: "Agent should confirm",
  needs_human: "Needs a human",
};

// Short versions for tables.
export const ROUTING_SHORT = { auto_route: "Auto", agent_confirm: "Confirm", needs_human: "Human" };

export const ROUTING_ORDER = ["auto_route", "agent_confirm", "needs_human"];

export const percent = (x, digits = 1) => `${(x * 100).toFixed(digits)}%`;

// Color class for a confidence number: green = routed automatically, amber = confirm, red = human.
export const confidenceClass = (x) => (x >= 0.9 ? "conf-high" : x >= 0.6 ? "conf-mid" : "conf-low");
