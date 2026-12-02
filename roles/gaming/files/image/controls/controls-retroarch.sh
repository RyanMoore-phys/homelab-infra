#!/bin/sh
# Managed by Ansible (gaming role). A "Controls" entry in the games menu: opens
# RetroArch's menu (NES, SNES, Game Boy, GBA, PS1, Genesis), including Input, without a game.
# The settings are kept on the games share; closing it returns to the menu.
exec retroarch --menu
