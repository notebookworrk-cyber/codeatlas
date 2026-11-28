import { a } from "./a";
import "react";

const local = require("./b");
const maybe = import("./a.js");

console.log(a, local, maybe);
