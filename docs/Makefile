# Minimal makefile for Sphinx documentation.
#   make -C docs html            build the HTML docs
#   make -C docs report html     run the tests with coverage first, so the docs include the results
SPHINXOPTS    ?= -W --keep-going
SPHINXBUILD   ?= sphinx-build
SOURCEDIR     = .
BUILDDIR      = _build
GENERATED     = docs/_generated

help:
	@$(SPHINXBUILD) -M help "$(SOURCEDIR)" "$(BUILDDIR)" $(SPHINXOPTS) $(O)

# Failing tests do not stop the docs build: the report page lists them.
report:
	-cd .. && python -m pytest -q -p no:cacheprovider --cov=orcastatus --cov-report=term \
		--cov-report=json:$(GENERATED)/coverage.json --cov-report=html:$(GENERATED)/html/coverage \
		--junitxml=$(GENERATED)/junit.xml

.PHONY: help report Makefile

%: Makefile
	@$(SPHINXBUILD) -M $@ "$(SOURCEDIR)" "$(BUILDDIR)" $(SPHINXOPTS) $(O)
