#!/bin/sh
# Managed by Ansible (gaming role). A "Controls" entry in the games menu: opens
# PPSSPP (PSP) settings, including Control mapping, without a game.
# The settings are kept on the games share; closing it returns to the menu.
exec PPSSPPSDL
