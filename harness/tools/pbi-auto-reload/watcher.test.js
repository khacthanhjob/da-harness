import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { beforeEach, test } from "node:test";
import { Watcher } from "./watcher.js";

let root, reportDir, modelDir, session, logs;

beforeEach(() => {
  root = fs.mkdtempSync(path.join(os.tmpdir(), "pbi-"));
  reportDir = path.join(root, "A.Report");
  modelDir = path.join(root, "A.SemanticModel");
  fs.mkdirSync(path.join(reportDir, ".pbi"), { recursive: true });
  fs.mkdirSync(modelDir);
  logs = [];
  session = {
    unsaved: false,
    reloads: [],
    async getApplicationState() { return { hasUnsavedChanges: this.unsaved }; },
    async reload(options) { this.reloads.push(options.reloadModelDefinition); }
  };
});

const create = (options) => new Watcher({ session, reportDir, modelDir, log: (m) => logs.push(m), ...options });
const write = (dir, name, text) => fs.writeFileSync(path.join(dir, name), text);

test("reloads the report once, after files settle", async () => {
  const w = create();
  assert.equal(await w.tick(), "idle");
  write(reportDir, "visual.json", "{}");
  assert.equal(await w.tick(), "settling");
  assert.equal(await w.tick(), "reloaded");
  assert.equal(await w.tick(), "idle");
  assert.deepEqual(session.reloads, [false]);
});

test("reloads the model too when TMDL changes", async () => {
  const w = create();
  write(modelDir, "TableA.tmdl", "table TableA");
  await w.tick();
  await w.tick();
  assert.deepEqual(session.reloads, [true]);
});

test("ignores Desktop's own .pbi folder", async () => {
  const w = create();
  write(path.join(reportDir, ".pbi"), "localSettings.json", "{}");
  assert.equal(await w.tick(), "idle");
});

test("waits while JSON is invalid, then reloads", async () => {
  const w = create();
  write(reportDir, "visual.json", "{");
  await w.tick();
  assert.equal(await w.tick(), "invalid-json");
  write(reportDir, "visual.json", "{ }");
  await w.tick();
  assert.equal(await w.tick(), "reloaded");
});

test("never discards unsaved work unless told to", async () => {
  session.unsaved = true;
  const w = create();
  write(reportDir, "visual.json", "{}");
  await w.tick();
  assert.equal(await w.tick(), "unsaved");
  assert.equal(await w.tick(), "unsaved");
  assert.equal(logs.length, 1);
  assert.deepEqual(session.reloads, []);

  const forced = create({ discardUnsaved: true });
  write(reportDir, "visual.json", "{  }");
  await forced.tick();
  assert.equal(await forced.tick(), "reloaded");
});

test("does not reload after a save in Desktop", async () => {
  session.unsaved = true;
  const w = create();
  await w.tick();
  write(reportDir, "visual.json", "{}");
  session.unsaved = false;
  assert.equal(await w.tick(), "saved-in-desktop");
  assert.equal(await w.tick(), "idle");
  assert.deepEqual(session.reloads, []);
});
