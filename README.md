# bom-change-review

`bom-review` compares two electronics BOM exports by reference designator. It reports parts added or removed and highlights changes to manufacturer part number, value, footprint, quantity, or any other shared CSV field.

The tool accepts comma, semicolon, tab, or pipe-delimited text files. It reads files locally, uses only the Python standard library, and never changes the input files.

## Install

Requires Python 3.10 or later.

```console
python -m pip install .
```

## Use

```console
bom-review bom-before.csv bom-after.csv
bom-review bom-before.csv bom-after.csv --designator-column "Ref Des" --columns "MPN,Value,Footprint,Qty"
bom-review bom-before.csv bom-after.csv --json
```

By default, the reference column is named `Designator`, and every shared column other than that field is compared. Use `--designator-column` and `--columns` for exports with different headers. Multiple reference designators in one cell may be separated by commas, semicolons, or spaces.

The command stops with a clear error when a designator is duplicated or a requested comparison column is missing. It does not expand compressed ranges such as `R1-R8`; export one designator per value or list them explicitly.

## License

MIT. See [LICENSE](LICENSE).
