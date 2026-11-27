# check_apcaccess

A Nagios/Icinga plugin that checks a value of an APC UPS, e.g. the battery
charge, the remaining runtime or the load. It reads the status of a running
apcupsd via `apcaccess`, locally or over the network.

```sh
check_apcaccess.py --field BCHARGE -w 50 -c 20
check_apcaccess.py -H ups-host --field TIMELEFT -w 15 -c 5
check_apcaccess.py --field LOADPCT -w 80 -c 95
```

```
APCUPSD OK - BCHARGE: 100 Percent|'BCHARGE'=100%;50:;20:;;
APCUPSD WARNING - LOADPCT: 83 Percent > 80|'LOADPCT'=83%;~:80;~:95;;
```

| Option | Meaning |
|---|---|
| `-f`, `--field` | The field of the `apcaccess` output to check, e.g. `BCHARGE`, `TIMELEFT`, `LOADPCT`, `LINEV`, `ITEMP` |
| `-w`, `-c` | WARNING or CRITICAL threshold (see below); both are optional |
| `--high` | Higher values are worse |
| `-H`, `-p` | Host and port of apcupsd (default: `localhost`, `3551`) |
| `-e` | The apcaccess binary; by default from `PATH`, `/usr/sbin` or `/sbin` |
| `-t` | Give up after this many seconds (default: 10) |
| `-v` | Print the `apcaccess` output to stderr |
| `-V` | Show the version |
| `-h` | Show the help |

## Thresholds

By default, lower values are worse, as for `BCHARGE` and `TIMELEFT`: the check
alerts when the value is below `-w` or `-c`, and `-c` must not be above `-w`.

Higher values are worse when `-c` is above `-w`, or with `--high`, as for
`LOADPCT` and `ITEMP`: the check then alerts when the value is above the
thresholds. Use `--high` when only one threshold is given.

Without thresholds the check is always OK and only collects the value as
perfdata. A field that is not a number, like `STATUS`, is shown as text; with
thresholds it is UNKNOWN.

If apcaccess fails, e.g. because apcupsd does not run or does not allow the
connection (`NETSERVER` and `NISIP` in `apcupsd.conf`), the check is UNKNOWN
with the error message of apcaccess.

## Tests

```sh
python3 -m unittest discover -s tests -v
```

The tests use a fake apcaccess and need no UPS.

## License

GPL-2.0-or-later, see [LICENSE](LICENSE).
