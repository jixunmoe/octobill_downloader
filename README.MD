# Octopus Energy bill downloader

- Octopus Energy: https://octopus.energy/

## Getting started

### Prepare environment

* Install [uv](https://docs.astral.sh/uv/getting-started/installation/) if not already installed.
* Setup virtual environment: `uv venv`
* Setup dependencies: `uv sync`
* Grab credentials (token)

### Grab credentials

* Open your browser
* Open devtools (`F12`) and navigate to the network tab
* Navigate and login to Dashboard: https://octopus.energy/dashboard/
* In the network tab, search for `graphql`, select one of the entry.
* In "Request Headers" section, locate `authorization` header
* Copy the value. It typically starts with `eyJ`
* Done!

### Download all bills

Script usage:

```shell
$ uv run python download_bills.py -h
usage: download_bills.py [-h] [-O OUTPUT_DIR] [-t TOKEN]

options:
  -h, --help            show this help message and exit
  -O, --output-dir OUTPUT_DIR
                        Directory to save downloaded bills to
  -t, --token TOKEN     Bearer token to use for authentication
```

Example:

```shell
uv run python download_bills.py -t "eyJ..." -O bills
```

Then wait for the script to finish. It should only take a few minutes to complete.
