<!-- Short and precise change note: to the point, no filler. -->

## What changed

One or two sentences on the change.

## Why

What it is for.

## How verified

```
command or step that confirmed the result
```

## Impact

What is touched: data, config, external calls.

---

Filled example.

## What changed

Flattened `analysis/`: the files from `analysis/forks/` moved one level up, the
subfolder is gone.

## Why

Drop an extra nesting level before growing the dataset.

## How verified

```
uv run ruff check analysis
uv run python -m py_compile analysis/*.py
```

## Impact

Only file locations and paths inside the scripts. Data is unchanged and no new
requests were made.
