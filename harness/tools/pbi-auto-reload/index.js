// Applies on-disk PBIP changes to Power BI Desktop without the "Apply external changes" click.
// Usage: npm start -- "C:\path\Sales.Report" [--discard-unsaved]
import fs from "node:fs";
import path from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { parseArgs } from "node:util";
import { openSession, resolveInstanceForReportFolder } from "@microsoft/powerbi-desktop-bridge-cli";
import { Watcher } from "./watcher.js";

const INTERVAL_MS = 1000;

function fail(message) {
  console.error(message);
  process.exit(1);
}

const { values, positionals } = parseArgs({
  allowPositionals: true,
  options: { "discard-unsaved": { type: "boolean", default: false } }
});
if (positionals.length !== 1) fail('Usage: npm start -- "<path to .Report folder or .pbip file>" [--discard-unsaved]');
if (process.platform !== "win32") fail("Power BI Desktop runs only on Windows.");

const reportDir = path.resolve(positionals[0].replace(/\.pbip$/i, ".Report"));
if (!/\.Report$/i.test(reportDir) || !fs.existsSync(reportDir)) {
  fail(`Not a PBIP report folder: ${reportDir}\nA .pbix must first be saved as .pbip (File > Save as).`);
}

const match = await resolveInstanceForReportFolder(reportDir);
if (match.status !== "matched") {
  for (const d of match.diagnostics ?? []) console.error(`${d.code}: ${d.message}`);
  fail(
    match.status === "multiple"
      ? "This report is open in more than one Power BI Desktop window. Close the extra ones."
      : "This report is not open in Power BI Desktop, or this Desktop version has no Desktop Bridge."
  );
}

const session = await openSession({ pid: String(match.instance.pid), waitMs: 60_000 });
try {
  const state = await session.getApplicationState({ waitMs: 60_000 });
  const modelDir = state.semanticModelDir || reportDir.replace(/\.Report$/i, ".SemanticModel");
  const watcher = new Watcher({
    session,
    reportDir,
    modelDir: path.resolve(modelDir),
    discardUnsaved: values["discard-unsaved"]
  });
  console.log(`Watching ${reportDir}\nPress Ctrl+C to stop.`);
  for (;;) {
    try {
      await watcher.tick();
    } catch (error) {
      if (error.code === "CONNECTION_LOST") throw error;
      console.error(`${error.code ?? "ERROR"}: ${error.message}`);
    }
    await sleep(INTERVAL_MS);
  }
} catch (error) {
  console.error(`${error.code ?? "ERROR"}: ${error.message}`);
  process.exitCode = 1;
} finally {
  session.dispose();
}
