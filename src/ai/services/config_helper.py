# services/config_applier.py

import os
import sys
import argparse
from typing import Optional

import ai.functions as func # Re-added import as func.debug/log is used

from ai.config import ProgramConfig, ProgramSetting
from ai.services.locale_service import LocaleService


def _t(key: str, /, **kwargs: object) -> str:
    """
    Retrieves a translated string using the locale service.

    :param key: The translation key to look up.
    :param kwargs: Keyword arguments to format into the string.
    :return: The translated string.
    """
    return LocaleService.get_instance().get(f"services.config_helper.{key}", **kwargs)


class CliConfig:
    """
    Applies command-line arguments to the ProgramConfig instance.

    This class is responsible for reading arguments parsed from the command line
    and updating the central ProgramConfig object with user-specified settings.
    """

    @staticmethod
    def apply_cli_args_to_config(config: ProgramConfig, args: Optional[argparse.Namespace]):
        """
        Applies command-line argument values to the program configuration.

        If args is None, no changes are made to the configuration.

        :param config: The ProgramConfig instance to be modified.
        :type config: ProgramConfig
        :param args: The namespace object containing parsed command-line arguments.
        :type args: Optional[argparse.Namespace]
        :return: None
        """
        if not args:
            return
        
        if args.model:
            config.set(ProgramSetting.MODEL_CONFIG_NAME, args.model)
            func.debug(f"CLI override: Model config set to '{args.model}'") 

        if getattr(args, "local", False):
            config.set(ProgramSetting.USE_LOCAL_SERVER, "never")
            func.debug("CLI override: USE_LOCAL_SERVER set to 'never' (--local)")

        if args.system:
            system_templates_dir = config.get(ProgramSetting.PATHS_SYSTEM_TEMPLATES) or os.path.join(func.get_root_directory(), "system", "system-prompt")
            filepath: str = os.path.join( system_templates_dir, args.system.replace(".md", "") + ".md")
            if os.path.exists(filepath):
                config.set(ProgramSetting.SYSTEM_PROMPT_FILE, filepath)
                func.debug(f"CLI override: System prompt file set to '{filepath}' (from --system)") 
            else:
                func.error(_t("error.system_prompt_not_found", system=args.system, filepath=filepath))
                sys.exit(1)

        if args.system_file:
            filepath = args.system_file
            if os.path.exists(filepath):
                config.set(ProgramSetting.SYSTEM_PROMPT_FILE, filepath)
                func.debug(f"CLI override: System prompt file set to '{filepath}' (from --system-file)") 
            else:
                func.error(_t("error.system_prompt_file_not_found", filepath=filepath))
                sys.exit(1)

        if hasattr(args, "print_log") and args.print_log is not None:
            config.set(ProgramSetting.PRINT_LOG,  args.print_log)
            func.debug(f"CLI override: PRINT_LOG set to { args.print_log}") 
        
        if hasattr(args, "print_debug") and args.print_debug is not None:
            config.set(ProgramSetting.PRINT_DEBUG,  args.print_debug)
            func.debug(f"CLI override: PRINT_DEBUG set to { args.print_debug}")   
            
        if hasattr(args, "no_out") and args.no_out is not None:
            config.set(ProgramSetting.PRINT_OUTPUT, not args.no_out)
            func.debug(f"CLI override: PRINT_OUTPUT set to {not args.no_out}") 
        
        func.LOCK_LOG = not config.get(ProgramSetting.PRINT_LOG)
        func.LOCK_DEBUG = not config.get(ProgramSetting.PRINT_DEBUG)