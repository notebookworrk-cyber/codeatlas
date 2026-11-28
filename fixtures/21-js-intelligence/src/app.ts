import React from "react";
import type { Foo } from "./types";
import { type A, B } from "./types";
import { helper } from "@lib/helper";
import { Button } from "@acme/ui";
import unknownPkg from "not-declared";

export class Widget extends React.Component {
  private secret = 1;

  constructor() {
    super();
  }

  render(): Foo {
    return { id: String(this.secret) };
  }
}

export const make = () => ({ a: B as A, helper });

enum Color {
  Red,
  Green,
}

type Pair<T> = [T, T];
