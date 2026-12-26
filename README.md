# Dutch postcode claim auditor

This static auditor compares documentation claims about Dutch and Netherlands postcodes and postal codes, or `nl.postcode`, with Python source evidence. Bare postcode and postal code phrases are not subjects. Fenced Markdown blocks are ignored.

Evidence consists only of calls to `validate` or `is_valid` from `stdnum.nl.postcode`, including imported aliases. Imports alone and calls to `compact` or other modules do not count. Finding IDs are:

```text
documented-nl-postcode-validation-claim-false
documented-no-nl-postcode-validation-claim-false
```

Install with `python3 -m pip install .`, then run:

```sh
nl-postcode-validation-claim-audit audit PATH --json --verbose
```

Findings return exit status 1; clean audits return 0, and usage or I/O errors return 2. Use `--ignore ID` to suppress a finding and `--version` to display the version. Evidence confined to tests yields medium severity for a contradicted denial; production evidence yields high severity.

Runtime uses only the Python standard library and requires Python 3.9 or newer. Run tests with `python3 -m unittest discover -s tests`; optional live checks require python-stdnum 2.2.
