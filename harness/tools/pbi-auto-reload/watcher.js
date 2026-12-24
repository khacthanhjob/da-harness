import fs from "node:fs";
import path from "node:path";

/** Files under `dir` as path -> "mtime:size". `.pbi` holds Desktop's own cache and settings. */
export function snapshot(dir) {
  const files = new Map();
  const walk = (current) => {
    for (const entry of fs.readdirSync(current, { withFileTypes: true })) {
      const full = path.join(current, entry.name);
      if (entry.isDirectory()) {
        if (entry.name !== ".pbi") walk(full);
      } else {
        const stat = fs.statSync(full);
        files.set(full, `${stat.mtimeMs}:${stat.size}`);
      }
    }
  };
  if (dir && fs.existsSync(dir)) walk(dir);
  return files;
}

export function changedFiles(before, after) {
  const all = new Set([...before.keys(), ...after.keys()]);
  return [...all].filter((file) => before.get(file) !== after.get(file));
}

function invalidJson(files) {
  return files.find((file) => {
    if (!/\.(json|pbir|pbism)$/i.test(file) || !fs.existsSync(file)) return false;
    try {
      JSON.parse(fs.readFileSync(file, "utf8").replace(/^\uFEFF/, ""));
      return false;
    } catch {
      return true;
    }
  });
}

/**
 * Reloads Desktop when project files change on disk. Call `tick()` repeatedly.
 * A change is applied only once the files are identical in two consecutive ticks,
 * so a multi-file edit causes one reload.
 */
export class Watcher {
  constructor({ session, reportDir, modelDir, discardUnsaved = false, log = console.log }) {
    Object.assign(this, { session, reportDir, modelDir, discardUnsaved, log });
    this.applied = this.read();
    this.previous = this.applied;
    this.wasUnsaved = false;
    this.lastNotice = "";
  }

  read() {
    return new Map([...snapshot(this.reportDir), ...snapshot(this.modelDir)]);
  }

  notice(message) {
    if (message !== this.lastNotice) this.log(message);
    this.lastNotice = message;
  }

  async tick() {
    const { hasUnsavedChanges } = await this.session.getApplicationState();
    const unsaved = hasUnsavedChanges === true;
    const savedInDesktop = this.wasUnsaved && !unsaved;
    this.wasUnsaved = unsaved;

    const current = this.read();
    if (savedInDesktop) {
      // Desktop wrote these files itself, so it already shows them.
      this.applied = this.previous = current;
      this.lastNotice = "";
      return "saved-in-desktop";
    }

    const settled = changedFiles(this.previous, current).length === 0;
    this.previous = current;
    const changed = changedFiles(this.applied, current);
    if (changed.length === 0) return "idle";
    if (!settled) return "settling";

    const broken = invalidJson(changed);
    if (broken) {
      this.notice(`Not reloading: invalid JSON in ${broken}`);
      return "invalid-json";
    }
    if (unsaved && !this.discardUnsaved) {
      this.notice(
        "Not reloading: Power BI Desktop reports unsaved changes that a reload would discard. " +
          "Saving in Desktop can overwrite the edits on disk. " +
          "Restart with --discard-unsaved to always take the files on disk."
      );
      return "unsaved";
    }

    const model = Boolean(this.modelDir) && changed.some((f) => f.startsWith(this.modelDir + path.sep));
    // Marked first: a rejected reload is reported once, then waits for the next edit.
    this.applied = current;
    this.lastNotice = "";
    await this.session.reload({ reloadModelDefinition: model, waitMs: 60_000 });
    this.log(`Reloaded ${model ? "report and semantic model" : "report"} (${changed.length} file(s) changed)`);
    return "reloaded";
  }
}
