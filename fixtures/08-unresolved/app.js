import missing from "./missing";
import externalPkg from "some-pkg";
import builtin from "node:fs";

console.log(missing, externalPkg, builtin);
