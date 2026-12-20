// Pattern: new-case. CadCraft 0.14.2 diagnostic conversion on copies. One process per direction.
import { readFileSync, writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
const [modulePath, input, output, format] = process.argv.slice(2);
const { CadSession } = await import(pathToFileURL(modulePath).href);
const session = await CadSession.open(new Uint8Array(readFileSync(input)), input);
const result = await session.save(format, { version: "2018" });
console.log(result.format, result.notes);
writeFileSync(output, result.bytes, { flag: "wx" });
