const fs = require("node:fs");
const path = require("node:path");

async function main() {
  const [runtime, language, segmentation = "auto"] = process.argv.slice(2);
  if (language !== "fas") throw new Error("Unconfigured OCR language");
  const langPath = path.join(runtime, "node_modules/@tesseract.js-data/fas/4.0.0_best_int");
  fs.accessSync(path.join(langPath, "fas.traineddata.gz"), fs.constants.R_OK);
  const { createWorker, PSM } = require(path.join(runtime, "node_modules/tesseract.js"));
  const modes = new Map([["auto", PSM.AUTO], ["single-block", PSM.SINGLE_BLOCK]]);
  if (!modes.has(segmentation)) throw new Error("Unconfigured OCR segmentation");
  const worker = await createWorker(language, 1, { langPath, cacheMethod: "none" });
  try {
    await worker.setParameters({ tessedit_pageseg_mode: modes.get(segmentation) });
    const { data } = await worker.recognize(fs.readFileSync(0), {}, { blocks: true });
    const blocks = (data.blocks || []).flatMap(block =>
      block.paragraphs.flatMap(paragraph =>
        paragraph.lines.map(line => ({ text: line.text, bounds: line.bbox }))
      )
    );
    process.stdout.write(JSON.stringify(blocks));
  } finally {
    await worker.terminate();
  }
}

main().catch(() => {
  process.stderr.write("Local OCR engine failed\n");
  process.exitCode = 1;
});
