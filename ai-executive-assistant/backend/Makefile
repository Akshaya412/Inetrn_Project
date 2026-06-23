# Run make targets from the project root (parent directory)
ROOT := ..

.PHONY: dev-backend dev-frontend setup install-backend test help

help:
	@$(MAKE) -C $(ROOT) help

dev-backend:
	@$(MAKE) -C $(ROOT) dev-backend

dev-frontend:
	@$(MAKE) -C $(ROOT) dev-frontend

setup:
	@$(MAKE) -C $(ROOT) setup

install-backend:
	@$(MAKE) -C $(ROOT) install-backend

test:
	@$(MAKE) -C $(ROOT) test
