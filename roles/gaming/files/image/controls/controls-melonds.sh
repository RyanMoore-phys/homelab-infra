#!/bin/sh
# Managed by Ansible (gaming role). A "Controls" entry in the games menu: opens
# melonDS (DS) settings, including Input and hotkeys, without a game.
# The settings are kept on the games share; closing it returns to the menu.
exec melonDS
