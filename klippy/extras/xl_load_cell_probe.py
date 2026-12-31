# klipperxl-eddy's stand-in for KlipperXL-Plus's xl_load_cell_probe.py
#
# KlipperXL-Plus's config files keep their [xl_load_cell_probe] sections, and
# its installer keeps rewriting them.  This module accepts those sections and
# does nothing with them, so the load cell is never read; the printer's probe
# is [xl_eddy_probe] / [probe_eddy_current] instead.  scripts/install.sh links
# it over KlipperXL-Plus's file, scripts/uninstall.sh links the original back.
#
# [xl_load_cell_probe] (no name) is also where the eddy probe gets loaded.  In
# KlipperXL-Plus's xl_base.cfg it stands before [xl_toolchanger], which
# replaces the probe's Z_OFFSET_APPLY_PROBE command and so has to come second.
#
# Copyright (C) 2026  klipperxl-eddy contributors
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging


class XLLoadCellRemoved:
    def __init__(self, config):
        if not config.has_section('xl_eddy_probe'):
            raise config.error(
                "klipperxl-eddy is installed but printer.cfg does not include"
                " its config: add [include xl_eddy.cfg], or run its"
                " scripts/uninstall.sh to use the load cell again")
        # every option must be read, or Klipper rejects the config
        for option in config.get_prefix_options(''):
            config.get(option)
        logging.info("[%s] ignored: this printer probes with an eddy current"
                     " sensor", config.get_name())


def load_config(config):
    removed = XLLoadCellRemoved(config)
    config.get_printer().load_object(config, 'xl_eddy_probe')
    return removed

def load_config_prefix(config):
    return XLLoadCellRemoved(config)
