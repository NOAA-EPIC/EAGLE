BASHSRCS = $(wildcard ../.github/scripts/*) format setup
COMMA    = ,
HELPERS  = vx zarr
MODULES  = data inference training visualization wxvx
PACKAGE  = eagle
STEPS    = data grids-and-meshes inference training vis-grid-global vis-grid-lam vis-obs-global vis-obs-lam vx-grid-global vx-grid-lam vx-obs-global vx-obs-lam vx-stageiv-lam
TOOLING  = config devenv env format lint realize shellcheck test typecheck unittest validate yamllint
VERBOSE  = $(if $(filter undefined,$(origin DEBUG)),, --verbose)

INSTALLDIR ?= conda
SHELL      := $(shell which bash)
NOW        := $(shell date -u +"%Y-%m-%dT%H:%M:%S")

export NOW

activate = @source $(INSTALLDIR)/etc/profile.d/conda.sh && conda activate $(1)
check    = @$(if $(1),,$(error $(2)= argument required))
exec     = set -x && uw execute$(VERBOSE) --config-file $(config) --module $(PACKAGE)/$(1)/$(2).py --classname $(3) --task $(4)
make     = $(MAKE) --no-print-directory
modenv   = $(env4mod_$(1))
modloop  = @set -eo pipefail && for mod in $(PACKAGE) $(MODULES); do $(make) mod=$$mod $(1); done
tasklist = @(set -x && uw execute$(VERBOSE) --module $(PACKAGE)/$(1)/$(2).py --classname $(3)) || true

env4mod_$(PACKAGE)    = base
env4mod_data          = data
env4mod_inference     = anemoi
env4mod_training      = anemoi
env4mod_visualization = visualization
env4mod_wxvx          = wxvx

.ONESHELL:
.PHONY: $(HELPERS) $(STEPS) $(TOOLING)

all:
	@echo Available targets:
	@echo
	@echo Pipeline steps: $(STEPS)
	@echo Tooling: $(TOOLING)
	@echo
	false

# For the config target, run 'make config compose=base:x:y' to compose configs
# base, x, and y.

config:
	$(call check,$(compose),compose)
	$(call activate,base)
	@(set -x && uw config compose$(VERBOSE) $(foreach x,$(subst :, ,$(compose)),config/$(x).yaml))

data:
	$(call activate,data)
	@$(make) grids-and-meshes
	@for x in global hrrr; do if [[ -n "$$(uw config realize -i $(config) --key-path zarrs.$$x 2>/dev/null)" ]]; then $(make) zarr source=$$x; fi; done

# For the [dev]env targets, run 'make env only=x,y' to build only environments
# x and y (and base, which is always included).

devenv:
	EAGLEDEV=1 $(MAKE) env

env:
	INSTALLDIR=$(INSTALLDIR) ./setup $(subst $(COMMA), ,$(only))

format:
	$(call activate,base)
	./format $(PACKAGE)

grids-and-meshes:
	$(call activate,data)
ifeq ($(task),?)
	$(call tasklist,data,grids_and_meshes,GridsAndMeshes)
else
	$(call check,$(config),config)
	$(call exec,data,grids_and_meshes,GridsAndMeshes,$(or $(task),provisioned_rundir))
endif

inference:
	$(call activate,anemoi)
ifeq ($(task),?)
	$(call tasklist,inference,inference,Inference)
else
	$(call check,$(config),config)
	$(call exec,inference,inference,Inference,$(or $(task),run) --batch)
endif

lint:
ifdef mod
	@echo "=> Linting package: $$mod"
	$(call activate,$(call modenv,$(mod)))
	ruff check $(PACKAGE)/$(if $(filter $(PACKAGE),$(mod)),*.py,$(mod))
else
	$(call modloop,lint)
endif

realize:
	$(call check,$(config),config)
	$(call activate,base)
	@(set -x && uw config realize$(VERBOSE) --input-file $(config)$(if $(update), --update-file $(update)))

shellcheck:
	$(call activate,base)
	@echo "=> Checking shell scripts"
	@(set -x && shellcheck --format=gcc --severity=info --shell=bash $(BASHSRCS))

test: lint shellcheck typecheck yamllint unittest

training:
	$(call activate,anemoi)
ifeq ($(task),?)
	$(call tasklist,training,training,Training)
else
	$(call check,$(config),config)
	$(call exec,training,training,Training,$(or $(task),run) --batch)
endif

typecheck:
ifdef mod
	@echo "=> Typechecking package: $$mod"
	$(call activate,$(call modenv,$(mod)))
	mypy $(PACKAGE)/$(if $(filter $(PACKAGE),$(mod)),*.py,$(mod))
else
	$(call modloop,typecheck)
endif

unittest:
ifdef mod
	@echo "=> Unit testing package: $$mod"
	$(call activate,$(call modenv,$(mod)))
	pytest $(if $(filter $(PACKAGE),$(mod)),,--cov=$(PACKAGE).$(mod) )$(PACKAGE)/$(if $(filter $(PACKAGE),$(mod)),*.py,$(mod))
else
	$(call modloop,unittest)
endif

validate:
	$(call check,$(config),config)
	$(call activate,base)
	@(set -x && uw config validate$(VERBOSE) --input-file $(config) --schema-file $(PACKAGE)/$(PACKAGE).jsonschema)

vis:
	$(call activate,visualization)
ifeq ($(task),?)
	$(call tasklist,visualization,visualization,Visualization)
else
	$(call check,$(config),config)
	$(call check,$(extent),extent)
	$(call check,$(truth),truth)
	$(call exec,visualization,visualization,Visualization,$(or $(task),plots) --key-path visualization.grid2$(truth).$(extent))
endif

vis-grid-global:
	@$(make) vis truth=grid extent=global

vis-grid-lam:
	@$(make) vis truth=grid extent=lam

vis-obs-global:
	@$(make) vis truth=obs extent=global

vis-obs-lam:
	@$(make) vis truth=obs extent=lam

vx:
	$(call activate,wxvx)
ifeq ($(task),?)
	$(call tasklist,wxvx,wxvx,VX)
else
	$(call check,$(config),config)
	$(call check,$(extent),extent)
	$(call check,$(truth),truth)
	$(call exec,wxvx,wxvx,WXVX,$(or $(task),run) --key-path vx.grid2$(truth).$(extent) --batch)
endif

vx-grid-global:
	@$(make) vx truth=grid extent=global

vx-grid-lam:
	@$(make) vx truth=grid extent=lam

vx-obs-global:
	@$(make) vx truth=obs extent=global

vx-obs-lam:
	@$(make) vx truth=obs extent=lam

vx-stageiv-lam:
	@$(make) vx truth=stageiv extent=lam

yamllint:
	$(call activate,base)
	@echo "=> Linting YAML configs"
	@(set -x && yamllint --no-warnings config/ envs/)

zarr:
	$(call activate,data)
ifeq ($(task),?)
	$(call tasklist,data,zarr,Zarr)
else
	$(call check,$(config),config)
	$(call check,$(source),source)
	$(call exec,data,zarr,Zarr,$(or $(task),run) --key-path zarrs.$(source) --batch)
endif
