# 5.2 Getting values and arguments (`frames`)

A shared module for getting values from game objects and LLM responses, replacing arguments inside a hook, and identifying the caller.
When a value cannot be obtained, none of the functions raise. Each returns its own fixed value.

## Getting and writing values

| Function | What it does |
|---|---|
| `frames.text_of(obj, name)` | Gets a string attribute. Returns None if the attribute is missing, getting it raises, or the value is not a string |
| `frames.field(holder, name, default=None)` | Gets one value from a dict key or an object attribute. Returns `default` if it does not exist or cannot be obtained. If the dict's value is None, returns None |
| `frames.set_field(holder, name, value)` | Writes a value in the same way as `field`. Returns `True` / `False` for whether it was written |
| `frames.attr(obj, name, default=frames.MISSING)` | Gets an attribute. Returns `default` if it is missing, and a string of the form `"<XxxError while reading>"` if getting it raised |
| `frames.is_number(value)` | Returns whether the value is an int or float and not a bool. `True` for `nan` / `inf`, `False` for `"3"` |
| `frames.to_number(value, default=None)` | Returns a number, or a string convertible to a number, as a number (table below) |

- Use `field` in processing where the same field is passed both as a dict and as an object, such as an LLM response (a pydantic model or a dict), or an `Item` instance and the save's dict
- `set_field` returns `False` for a model that cannot be changed (frozen) or a value of the wrong type. The caller does the logging
- Do not use `isinstance(value, (int, float))` to test for a number. `True` passes the test as the number 1

Return values of `to_number`:

| Value | Return value |
|---|---|
| int / float | As is (the type does not change either) |
| string | int if the value is integral, otherwise float (`"3"` and `"3.0"` give 3, `"2.5"` gives 2.5, `"+4"` gives 4). `default` if it cannot be converted to a number |
| bool, None, a list, `Decimal` and so on | `default` |

If you always need a float, use `float(to_number(v))`.
To turn a value in an LLM response into an integer within a range, use `llm.whole` ([§5.3](llm.md#53-the-shared-llm-module-llm)).

### Handling `MISSING`

`frames.MISSING` is a value for distinguishing "no such attribute" from None. It is actually a string (`"<missing>"`).

- Check whether an attribute exists with `is frames.MISSING`
- To compare the obtained value with another value, pass a default, as in `frames.attr(w, "source", None)`. Comparing with `==` while the value is `MISSING` makes all objects that lack the attribute match each other
- If you need a string, use `text_of`, not `attr`. `isinstance(value, str)` excludes neither `MISSING` nor the string that represents a failure, and no exception is raised

## Getting and replacing arguments

Use these inside `@ctx.wrap`.
The caller is compiled code, so do not assume whether an argument is passed by position or by keyword.

| Function | What it does |
|---|---|
| `frames.arg(args, kwargs, name, index, default=None)` | Gets one argument. The keyword arguments are checked first |
| `frames.replace_arg(args, kwargs, name, index, value, insert=False)` | Replaces the value in the form it was passed in (positional or keyword) and returns `(args, kwargs, whether it was replaced)` |

- `index` is a position (counted from 0) or a list of argument names in order (`("quest_data", "player", ...)`). For a name that is not in the list, only the keyword arguments are checked
- `replace_arg` does nothing if the argument was passed in neither form. With `insert=True` it adds a keyword argument, but `TypeError` is raised if the original function does not accept an argument of that name

## Formatting strings

| Function | What it does |
|---|---|
| `frames.short(value, limit)` | Truncates to `limit` characters for display and logs. None becomes an empty string. With `limit=None` it only strips surrounding whitespace |
| `frames.short(value, limit, collapse=True)` | Collapses newlines, tabs and full-width spaces into one half-width space, then truncates. `collapse` is a keyword-only argument |
| `frames.safe_format(template, **values)` | Embeds values in a format string written in the settings. A name without a value stays as `{name}`, and an invalid format returns the original string |

- The "…" that `short` adds when it truncates goes after the `limit` characters
- To replace currency notation as well, use `ui.fill_template` ([§5.1.3](ui.md#513-list-by-use))

## Identifying the caller

Used by MODs that investigate the game.

| Function | What it does |
|---|---|
| `frames.caller()` | Returns a string joining the callers on the game's side, nearest first. Hook wrappers sit in between, so do not identify a caller by the number of frames |
| `frames.mod_caller(start, own_file=None, scan_depth=80)` | If the call started in a MOD, returns a description of that position. Returns None if it started in the game |
| `frames.passes_to_orig(frame, inner)` | Returns whether that MOD frame is in the middle of calling the `orig` it received |
| `frames.owner_of(code)` | Returns the class that defines the code object of `method_1` or `execute`, in the form "class.method". Returns None if it cannot be identified |
| `frames.repr_value(value)` | Returns a short string representation of a value. For a dict, returns the keys and their types |
| `frames.format_locals(...)` | Returns the local variables of each frame on the game's side as a string, from an exception's traceback |
| `frames.describe_instance(...)` | Returns the object's type name and the values of its id and name attributes as a string |

<!-- ja-source: 0=da39a3ee5e 1:5.2=265b81e8ae 2=5a5afb9a39 3=31759a155e 4=b27e4769b6 5=fb2ae6ee57 6=461f5d11f5 -->
