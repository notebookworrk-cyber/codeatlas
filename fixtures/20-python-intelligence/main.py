import os
import numpy as np
importlib.import_module("pkg.dynamic")
from pkg import sub
from pkg.base import Base


class Service(Base):
    """A documented service."""

    value: int = 1

    def run(self, name: str) -> str:
        def inner() -> str:
            return name

        return inner()


result = Service().run("x")
