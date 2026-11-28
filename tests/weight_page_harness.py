"""
Runs the weight page's own <script> in Node.js against a stub page, so tests can see what the page drew and what
it did, step by step. The stub has just enough of a page for that script: elements that remember their value,
their HTML and the classes toggled on them, a fetch that answers from a list of entries, and a Chart that counts
how often it is drawn and taken down.

A step is a piece of JavaScript run inside the page after it has loaded, one after another, with the page's own
functions and `document.getElementById` in reach. `server.entries` is what the stub server answers a GET with. Any
other request is recorded in "requests" and answered with the reply given for its method (200 and {} if none): a
status and a body, or "offline" for a request that cannot reach the server, or "nonJson" for an answer that is not
JSON. Every question the page asks with confirm() is recorded in "dialogs" and answered yes, or no when the page
is loaded with confirm=False. A step can `return` a value, which comes back as "result".
"""

import json
import shutil
import subprocess
from datetime import date, timedelta
from pathlib import Path

import pytest

WEIGHT_PAGE = Path(__file__).parent.parent / "templates" / "weight.html"

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="runs the page script with Node.js")

RUNNER = r"""
const fs = require('fs');
const vm = require('vm');

const config = __CONFIG__;
const html = fs.readFileSync(config.page, 'utf8');
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];

const elements = {};
function element(id) {
  if (!elements[id]) {
    const classes = {};
    elements[id] = {
      value: '', max: '', innerHTML: '', classes,
      classList: { toggle(name, force) { classes[name] = force === undefined ? !classes[name] : Boolean(force); } },
    };
  }
  return elements[id];
}

const charts = [];
let destroyed = 0;
class StubChart {
  constructor(canvas, chartConfig) { charts.push(chartConfig); }
  destroy() { destroyed += 1; }
}

const requests = [];
const dialogs = [];
const server = { entries: config.entries };
function fetchStub(url, options) {
  const method = (options && options.method) || 'GET';
  if (method === 'GET') {
    if (config.pending) return new Promise(() => {});
    return Promise.resolve({ ok: true, status: 200, json: async () => server.entries });
  }
  requests.push({ method, url, body: options.body ? JSON.parse(options.body) : null });
  const reply = config.replies[method] || { status: 200, body: {} };
  if (reply.offline) return Promise.reject(new TypeError('Failed to fetch'));
  if (reply.nonJson) {
    return Promise.resolve({ ok: false, status: reply.status || 500, json: async () => { throw new SyntaxError('Unexpected token <'); } });
  }
  return Promise.resolve({ ok: reply.status < 400, status: reply.status, json: async () => reply.body });
}
const sandbox = {
  document: { getElementById: element },
  fetch: fetchStub,
  Chart: StubChart,
  confirm: (message) => { dialogs.push(message); return config.confirm; },
  server,
};
vm.createContext(sandbox);

const pause = () => new Promise((resolve) => setTimeout(resolve, 20));

(async () => {
  let error = null;
  let result = null;
  try {
    vm.runInContext(script, sandbox);
    await pause();
    for (const step of config.steps) {
      result = await vm.runInContext(`(async () => { ${step} })()`, sandbox);
      await pause();
    }
  } catch (e) {
    error = String(e && e.message ? e.message : e);
  }
  const elementsSeen = {};
  for (const id of config.ids) {
    elementsSeen[id] = { value: element(id).value, html: element(id).innerHTML, classes: element(id).classes };
  }
  console.log(JSON.stringify({
    error,
    result,
    current: element('currentWeightBox').innerHTML,
    history: element('historyTable').innerHTML,
    hidden: { rangeRow: element('rangeRow').classes.hidden ?? null, chartWrap: element('chartWrap').classes.hidden ?? null },
    requests,
    dialogs,
    charts: charts.length,
    destroyed,
    chartLabels: charts.length ? charts[charts.length - 1].data.labels : [],
    elements: elementsSeen,
  }));
})();
"""


def run_weight_page(entries, steps=(), ids=(), pending=False, replies=None, confirm=True) -> dict:
    """Load the page with `entries` as what the server has, run the steps, and report what the page did.

    ids are the elements whose value, HTML and classes to report as "elements". pending=True makes the
    server never answer, which is what the page looks like while it is still waiting. replies maps a request
    method to the reply to give, e.g. {"PUT": {"status": 409, "body": {"error": "..."}}}. confirm is the answer
    given to every confirm() question the page asks.
    """
    config = {
        "page": str(WEIGHT_PAGE), "entries": entries, "steps": list(steps), "ids": list(ids),
        "pending": pending, "replies": replies or {}, "confirm": confirm,
    }
    code = RUNNER.replace("__CONFIG__", json.dumps(config))
    result = subprocess.run(["node", "-e", code], capture_output=True, text=True, timeout=60)
    if result.returncode != 0:
        raise RuntimeError(result.stderr)
    return json.loads(result.stdout)


def entry(entry_id: int, days_ago: int, weight_kg: float) -> dict:
    return {"id": entry_id, "weight_kg": weight_kg, "logged_date": (date.today() - timedelta(days=days_ago)).isoformat()}
