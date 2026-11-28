from .base import Base


class Helper(Base):
    @staticmethod
    def build():
        return 1


def outer():
    class Nested:
        pass

    def inner():
        return Nested

    return inner
