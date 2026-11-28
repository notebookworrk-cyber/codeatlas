def complicated(values: list[int]) -> int:
    total = 0
    for value in values:
        if value > 0 and value < 100:
            for inner in range(value):
                if inner % 2 == 0 or inner % 3 == 0:
                    total += inner
                else:
                    total -= 1
        elif value < 0:
            try:
                total += int(str(value))
            except ValueError:
                total = 0
    while total < -5:
        total += 1
    matched = [x for x in values if x % 2 if x % 5]
    for label in ("a", "b"):
        if label == "a" or label == "b":
            total += len(matched)
    return total


def simple() -> int:
    return 1
