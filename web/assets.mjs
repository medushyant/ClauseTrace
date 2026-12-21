import { copyFileSync, mkdirSync } from "node:fs";
const destination = "dist/vendor";
mkdirSync(destination, { recursive: true });
for (const file of [
  "swagger-ui-bundle.js",
  "swagger-ui.css",
  "swagger-ui-bundle.js.LICENSE.txt",
  "LICENSE",
  "NOTICE",
]) {
  copyFileSync(
    "node_modules/swagger-ui-dist/" + file,
    destination + "/" + file,
  );
}
for (const font of ["public-sans", "source-serif-4"]) {
  copyFileSync(
    "node_modules/@fontsource-variable/" + font + "/LICENSE",
    destination + "/" + font + ".txt",
  );
}
for (const pkg of ["react", "react-dom", "scheduler", "diff", "lucide-react"]) {
  copyFileSync(
    "node_modules/" + pkg + "/LICENSE",
    destination + "/" + pkg + ".txt",
  );
}
