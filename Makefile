##
# Makefile for the RISC OS ZipInfo and ZipFile modules.
#
# Run all the tests:
#   - `make all`
#   - With another Python: `make all PYTHON=python2`
#
# Run some of the tests:
#   - Unit tests, in a virtual environment: `make tests`
#   - Tests of the command line tools: `make inttests`
#   - Unit tests, with a coverage report: `make coverage`
#
# Create the source archive in `dist`:
#   - `make archive`
#
# Remove generated files:
#   - `make clean`

SHELL = /bin/bash
PYTHON ?= python
VENV ?= venv-${PYTHON}

ifeq (${PYTHON},python2)
VIRTUALENV = virtualenv2
else
VIRTUALENV = virtualenv
endif

IN_VENV = source "${VENV}/bin/activate" &&

OUTPUT_FORMAT = --show-diff

.PHONY: all help setup artifacts inttests tests coverage archive package clean

all: tests inttests

# `make help` generates its message from the comment at the top of the file
help:
	@sed -E '/^$$/q ; /^([^#]|#[#!])/ d ; s/^#+ ?//' < Makefile

setup: ${VENV}/marker

artifacts:
	mkdir -p artifacts

${VENV}/marker:
	-rm -rf "${VENV}"
	${VIRTUALENV} -p "${PYTHON}" "${VENV}"
	source "${VENV}/bin/activate" && pip install -r requirements-test.txt
	touch "${VENV}/marker"

tests: setup artifacts
	${IN_VENV} ${PYTHON} rozipinfo_test.py -v

inttests: artifacts
	${PYTHON} rozipfile_test.py -v
	./test.pl --show-command ${OUTPUT_FORMAT} --junitxml artifacts/inttest-${PYTHON}.xml "${PYTHON}" .

coverage: setup
	-rm -rf .coverage
	${IN_VENV} TEST_WITH_COVERAGE=1 ${PYTHON} rozipinfo_test.py -v

archive: tests inttests
	./package.sh

# The previous name for 'archive'
package: archive

clean:
	rm -rf artifacts dist rozipinfo.egg-info __pycache__ venv-python venv-python2 venv-python3 "${VENV}"
	rm -f .coverage rozipfile.pyc rozipinfo.pyc
