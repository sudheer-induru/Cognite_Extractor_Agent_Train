"""Wrapper script for the __COMPONENT__ extractor execution.

This module provides a wrapper for running CDF extractors with enhanced functionality:
- Configuration file processing with Azure Key Vault and environment variable interpolation
- Azure File Share config download support
- Logging infrastructure setup with Azure Monitor integration
- Signal handling for graceful shutdown
- Log parsing and forwarding from child extractor process

The wrapper orchestrates the complete extraction process from configuration parsing
to extractor execution and log management.
"""
import argparse
import datetime
import logging
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from logging import Logger

import yaml
from azure.identity import DefaultAzureCredential
from azure.keyvault.secrets import SecretClient
from azure.monitor.opentelemetry import configure_azure_monitor
from azure.storage.file import FileService

import app_metrics  # type: ignore

tmpdir = tempfile.gettempdir()

process_to_signal = None

logger: Logger


class NoAzureInfoFilter(logging.Filter):
    """Logging filter that suppresses Azure INFO-level logs and adds app context.

    This filter suppresses Azure SDK INFO-level logs to reduce noise and adds
    application context metrics to all log records.

    Methods
    -------
    filter(record)
        Filter log records based on Azure logger name and level.
    """

    def filter(self, record):
        """Filter log records based on Azure logger name and level.

        Parameters
        ----------
        record : logging.LogRecord
            The log record to filter.

        Returns
        -------
        bool
            True if the record should be logged, False otherwise.
        """
        global logger
        for k, v in app_metrics.appContext.items():
            setattr(record, k, v)
        if record.name.startswith("azure."):
            if record.levelno <= logging.INFO:
                return False
        if logger and record.levelno < logger.level:
            return False
        return True


config = None
interpolated_config: dict
secrets_client = None
newConfigPath = None


def to_abs_path(path):
    """Convert a path to absolute path.

    Parameters
    ----------
    path : str
        The path to convert.

    Returns
    -------
    str
        The absolute path.
    """
    if os.path.isabs(path):
        return path
    return os.path.abspath(path)


def download_config_if_needed():
    """Download configuration file from Azure File Share if not available locally.

    If the config file is not available at the path specified in args.config_file,
    this function downloads it from an Azure File Share and updates args.config_file
    to point to the downloaded temporary file.

    Notes
    -----
    Requires STORAGEACCOUNT_NAME and SAS_TOKEN environment variables.
    """
    global args
    try:
        with open(args.config_file) as conf:
            _ = conf.read()
    except Exception as e:
        logger.info(f"file {args.config_file} not available {e}")
        # ok, config file not available here
        account_name = os.environ["STORAGEACCOUNT_NAME"]
        share_name = "configs"
        file_name = os.path.basename(args.config_file)
        directory_name = "configs"
        # Create the share client using DefaultAzureCredential
        share_client = FileService(account_name=account_name, sas_token=os.environ["SAS_TOKEN"])

        content = share_client.get_file_to_bytes(
            share_name=share_name, directory_name=directory_name, file_name=file_name
        ).content
        # mkstemp picks a unique name and creates the file owner-only (0600) in the
        # system temp directory, rather than a fixed, world-readable path under /tmp.
        fd, tmpconfig = tempfile.mkstemp(prefix="__COMPONENT__-config-", suffix=f"-{file_name}")
        with os.fdopen(fd, "wb") as f:
            f.write(content)
        logger.info(f"downloaded config to {tmpconfig}")
        args.config_file = tmpconfig


def is_debug():
    """Check if debug mode is enabled via DEBUG environment variable.

    Returns
    -------
    bool
        True if DEBUG environment variable is set to a truthy value.
    """
    return os.environ.get("DEBUG", "").lower() in ["true", "1", "t", "y", "yes"]


def reset_log_levels(args):
    """Configure logging levels based on verbosity settings.

    Sets logger to DEBUG if verbose flag is set or DEBUG environment variable is true,
    otherwise sets to INFO. Also configures Azure and urllib3 loggers.

    Parameters
    ----------
    args : argparse.Namespace
        Parsed command-line arguments containing verbose flag.
    """
    global logger
    logging.getLogger().setLevel(logging.INFO)
    if args.verbose or is_debug():
        logger.setLevel(logging.DEBUG)
        logger.warning("logging set to level DEBUG")
    else:
        logger.setLevel(logging.INFO)
        logger.info("logging set to level INFO")
    logging.getLogger("azure").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.INFO)
    logger.info(f"logger level is {logger.level}")


def setup_logs():
    """Initialize logging infrastructure.

    Sets up console handler with custom formatting, configures Azure Monitor
    if connection string is available, and applies NoAzureInfoFilter to all handlers.
    """
    global logger
    global args
    app_metrics.initAppMetricContext()
    logger = logging.getLogger("tte")
    if "APPLICATIONINSIGHTS_CONNECTION_STRING" in os.environ:
        from azure.monitor.opentelemetry import configure_azure_monitor

        configure_azure_monitor(connection_string=os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING"))
        logger.info("configure_azure_monitor done", extra=app_metrics.appContext)

    consoleHandler = logging.StreamHandler()
    consoleHandler.setFormatter(
        logging.Formatter(
            fmt="%(asctime)s.%(msecs)03d %(levelname)-8s %(name)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
        )
    )
    logging.getLogger().addHandler(consoleHandler)
    for h in logging.getLogger().handlers:
        h.addFilter(NoAzureInfoFilter())
    # logger.info("log INFO test"extra=app_metrics.appContext)
    reset_log_levels(args)


def parse_args():
    """Parse command-line arguments for the extractor wrapper.

    Returns
    -------
    argparse.Namespace
        Parsed arguments with absolute paths.

    Notes
    -----
    Falls back to EXTRACTOR_PROGRAM and CONFIG_FILE environment variables
    if positional arguments are not provided.
    """
    parser = argparse.ArgumentParser(
        prog="run_wrapper", description="fix the config and run an extractor", epilog="dont mess with extractors"
    )

    parser.add_argument("-v", "--verbose", action="store_true")  # on/off flag
    parser.add_argument("-w", "--no-logging-fix", action="store_true")  # on/off flag
    parser.add_argument("-n", "--no-logging-wrap", action="store_true")  # on/off flag
    parser.add_argument("-i", "--no-appinsights", action="store_true")  # on/off flag

    parser.add_argument(
        "extractor_program", nargs="?", default=os.environ.get("EXTRACTOR_PROGRAM")
    )  # positional  argument
    parser.add_argument("config_file", nargs="?", default=os.environ.get("CONFIG_FILE"))  # positional argument

    args = parser.parse_args()

    args.extractor_program = to_abs_path(args.extractor_program)
    args.config_file = to_abs_path(args.config_file)

    # logger.debug(f"{args.extractor_program}, {args.config_file}")

    return args


class KVTag(yaml.YAMLObject):
    """YAML tag handler for Azure Key Vault secrets.

    Allows YAML configuration files to reference Key Vault secrets using
    the !keyvault tag. Secrets are retrieved when the tag is represented.

    Attributes
    ----------
    yaml_tag : str
        The YAML tag identifier (!keyvault).
    key : str
        The name of the Key Vault secret.

    Methods
    -------
    from_yaml(loader, node)
        Create KVTag from YAML node.
    to_yaml(dumper, data)
        Serialize KVTag to YAML.
    """

    yaml_tag = "!keyvault"

    def __init__(self, key):
        """Initialize KVTag with secret key name.

        Parameters
        ----------
        key : str
            The name of the Key Vault secret.
        """
        self.key = key

    def __repr__(self):  # type: ignore
        """Retrieve secret value from Key Vault or return placeholder.

        Returns
        -------
        str
            The secret value from Key Vault, or a placeholder if secrets_client is not initialized.
        """
        global secrets_client
        if secrets_client is None:
            return f'!keyvault "{self.key}"'
        else:
            return secrets_client.get_secret(self.key).value

    @classmethod
    def from_yaml(cls, loader, node):
        """Construct KVTag from YAML node.

        Parameters
        ----------
        loader : yaml.Loader
            YAML loader instance.
        node : yaml.Node
            YAML node containing the secret key name.

        Returns
        -------
        KVTag
            New KVTag instance.
        """
        return KVTag(node.value)

    @classmethod
    def to_yaml(cls, dumper, data):
        """Serialize KVTag to YAML representation.

        Parameters
        ----------
        dumper : yaml.Dumper
            YAML dumper instance.
        data : KVTag
            KVTag instance to serialize.

        Returns
        -------
        yaml.Node
            YAML scalar node representation.
        """
        return dumper.represent_scalar(cls.yaml_tag, data.key)


class EnvTag(yaml.YAMLObject):
    """YAML tag handler for environment variables.

    Allows YAML configuration files to reference environment variables using
    the !env tag.

    Attributes
    ----------
    yaml_tag : str
        The YAML tag identifier (!env).
    key : str
        The name of the environment variable.

    Methods
    -------
    from_yaml(loader, node)
        Create EnvTag from YAML node.
    to_yaml(dumper, data)
        Serialize EnvTag to YAML.
    """

    yaml_tag = "!env"

    def __init__(self, key):
        """Initialize EnvTag with environment variable name.

        Parameters
        ----------
        key : str
            The name of the environment variable.
        """
        self.key = key

    def __repr__(self):  # type: ignore
        """Return string representation of the environment variable tag.

        Returns
        -------
        str
            String representation of the tag.
        """
        return f'!env "{self.key}"'

    @classmethod
    def from_yaml(cls, loader, node):
        """Construct EnvTag from YAML node.

        Parameters
        ----------
        loader : yaml.Loader
            YAML loader instance.
        node : yaml.Node
            YAML node containing the environment variable name.

        Returns
        -------
        EnvTag
            New EnvTag instance.
        """
        return EnvTag(node.value)

    @classmethod
    def to_yaml(cls, dumper, data):
        """Serialize EnvTag to YAML representation.

        Parameters
        ----------
        dumper : yaml.Dumper
            YAML dumper instance.
        data : EnvTag
            EnvTag instance to serialize.

        Returns
        -------
        yaml.Node
            YAML scalar node representation.
        """
        return dumper.represent_scalar(cls.yaml_tag, data.key)


def replace_env(m):
    """Replace environment variable reference with its value.

    Parameters
    ----------
    m : re.Match
        Regex match object containing environment variable reference.

    Returns
    -------
    str
        The environment variable value, or the original match if not found.
    """
    envvar = m.group(2)
    value = os.environ.get(envvar)
    if not value:
        value = m.group(1)
        logger.warning(f"could find environment variable {envvar}")
    logger.debug(f"found match {m.group(1)} replacing envvar {envvar} with value {value}")
    return value


def interpolate_env(text):
    """Interpolate environment variables in text using ${VAR} syntax.

    Parameters
    ----------
    text : str
        Text containing environment variable references.

    Returns
    -------
    str
        Text with environment variables replaced by their values.
    """
    regex = re.compile(r"(\$\{([^\}]+)\})")
    return re.sub(regex, replace_env, text)


def parse_config():
    """Parse and process YAML configuration file.

    Loads the configuration file, processes Azure Key Vault and environment
    variable tags, configures Application Insights if available, and creates
    a modified configuration file for the extractor.

    Returns
    -------
    dict
        Parsed configuration dictionary.

    Notes
    -----
    Updates global variables: config, interpolated_config, newConfigPath.
    Creates a temporary configuration file with processed secrets.
    """
    global config
    global interpolated_config
    global newConfigPath

    # Register custom YAML tags for config processing
    yaml.SafeLoader.add_constructor("!keyvault", KVTag.from_yaml)
    yaml.SafeLoader.add_constructor("!env", EnvTag.from_yaml)
    yaml.SafeDumper.add_multi_representer(EnvTag, EnvTag.to_yaml)
    yaml.SafeDumper.add_multi_representer(KVTag, KVTag.to_yaml)

    # Load initial config
    with open(args.config_file) as conf:
        config = yaml.safe_load(conf)
    interpolated_config = config

    # Process Azure Key Vault configuration if present
    if "azure-keyvault" in config:
        vault_config = config["azure-keyvault"]
        vault_name = vault_config["keyvault-name"]

        global secrets_client
        KVUri = f"https://{vault_name}.vault.azure.net"
        logger.info(f"wrapper using keyvault from config  {vault_name}")

        # Initialize Key Vault client with managed identity
        credential = DefaultAzureCredential(managed_identity_client_id=os.environ.get("AZURE_MANAGED_ID"))
        secrets_client = SecretClient(vault_url=KVUri, credential=credential)

        # Re-parse config with environment variable interpolation
        with open(args.config_file) as conf:
            env_interpolated = interpolate_env(conf.read())
            interpolated_config = yaml.safe_load(env_interpolated)

        # Configure Application Insights telemetry
        if not args.no_appinsights:
            if "APPLICATIONINSIGHTS_CONNECTION_STRING" not in os.environ:
                cs = secrets_client.get_secret("APPLICATIONINSIGHTS-CS")
                if cs:
                    os.environ["APPLICATIONINSIGHTS_CONNECTION_STRING"] = cs.value  # type: ignore
            if "APPLICATIONINSIGHTS_CONNECTION_STRING" in os.environ:
                os.environ["OTEL_SERVICE_NAME"] = (
                    f"{os.environ.get('APP_LOCATION', 'undef')}"
                    f"-{os.environ.get('APP_SITE', 'undef')}"
                    f"-{os.environ['APP_ENVIRONMENT']}"
                    f"-{os.environ['APP_COMPONENT']}-{os.environ.get('APP_SUBCOMPONENT')}"
                )
                os.environ["OTEL_RESOURCE_ATTRIBUTES"] = (
                    "extractor=__COMPONENT__,location="
                    f"{os.environ.get('APP_LOCATION', 'undef')},"
                    f"site={os.environ.get('APP_SITE', 'undef')},"
                    f"environment={os.environ['APP_ENVIRONMENT']},"
                    f"component={os.environ['APP_COMPONENT']},"
                    f"subcomponent={os.environ['APP_SUBCOMPONENT']},"
                    f"cogproj={os.environ['COGNITEPROJECT']}"
                )

                configure_azure_monitor(connection_string=os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING"))
                reset_log_levels(args)
                logger.info("late configure_azure_monitor done", extra=app_metrics.appContext)

        # Handle Key Vault authentication credentials
        if vault_config.get("authentication-method") == "client-secret":
            # Extract client credentials from config and set as env vars
            # (extractor framework cannot directly retrieve from Key Vault)
            client_id = str(interpolated_config["azure-keyvault"]["client-id"])
            tenant_id = str(interpolated_config["azure-keyvault"]["tenant-id"])
            client_secret = str(interpolated_config["azure-keyvault"]["secret"])
            os.environ["AZURE_CLIENT_ID"] = client_id
            logger.info(f"for keyvault, using AZURE_CLIENT_ID={client_id}")
            os.environ["AZURE_CLIENT_SECRET"] = client_secret
            os.environ["AZURE_TENANT_ID"] = tenant_id
            vault_config["authentication-method"] = "default"
            del vault_config["client-id"]
            del vault_config["tenant-id"]
            del vault_config["secret"]
            logger.info(f"for keyvault, using AZURE_CLIENT_ID={client_id}")
        elif "client-id" not in vault_config:
            # Retrieve credentials from Key Vault secrets
            client_id = secrets_client.get_secret("keyvault-client-id").value
            os.environ["AZURE_CLIENT_ID"] = client_id  # type: ignore
            logger.info(f"for keyvault, using AZURE_CLIENT_ID={client_id}")
            os.environ["AZURE_CLIENT_SECRET"] = secrets_client.get_secret("keyvault-client-secret").value  # type: ignore
            vault_config["authentication-method"] = "default"

    # Create temporary config file for extractor with processed secrets
    newConfigFn = f"config.{os.getpid()}.yml"
    newConfigPath = os.path.join(tmpdir, newConfigFn)

    # Override logging configuration to use temporary log file
    logsPath = None
    if not args.no_logging_fix:
        logsfn = f"extractor.{os.getpid()}.log"
        logsPath = os.path.join(tmpdir, logsfn)
        # old_logging_conf = config.get("logger") or {}
        new_logging_conf = {
            "file": {"level": "INFO", "path": logsPath},
            "console": {
                "level": "INFO",
            },
        }

        config["logger"] = new_logging_conf
        logger.info(f"patching logs => {new_logging_conf}")

    with open(newConfigPath, "w") as newconf:
        yaml.dump(config, newconf)
    # with open(newConfigPath+".int", "w") as newconf:
    #    yaml.dump (interpolated_config, newconf)

    return config


def execute(cmd):
    """Execute a command and yield stdout lines.

    Parameters
    ----------
    cmd : list of str
        Command and arguments to execute.

    Yields
    ------
    str
        Lines from the command's stdout.

    Raises
    ------
    subprocess.CalledProcessError
        If the command exits with a non-zero return code.
    """
    global process_to_signal
    popen = subprocess.Popen(
        cmd, shell=False, stderr=subprocess.STDOUT, stdout=subprocess.PIPE, universal_newlines=True
    )
    process_to_signal = popen
    yield from (stdout_line for stdout_line in iter(popen.stdout.readline, ""))  # type: ignore
    popen.stdout.close()  # type: ignore
    return_code = popen.wait()
    if return_code:
        msg = f"extractor failed (exit code {return_code})."
        logger.error(msg)
        raise subprocess.CalledProcessError(return_code, cmd)


# logsre = re.compile("([^ \[]*)\[([^ \]*) *\](.*)\s*([^ \-] *- ?)(.*)")
regex0 = re.compile(r" +\[((INFO)|(DEBUG)|(WARNING)|(ERROR)) *\] ")
regex1 = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(\.\d{3,6})*( UTC)?) +")
regex2 = re.compile(r" +- ")
regex3 = re.compile(r" +")
regex4 = re.compile(r" ")

traceback_seen = False


def doParseLog(log):
    """Parse and process log output from the extractor.

    Extracts timestamp, log level, category, and message from log lines
    and forwards them to the configured logger with proper formatting.

    Parameters
    ----------
    log : str
        Log line to parse.

    Notes
    -----
    If args.no_logging_wrap is True, logs are printed directly to stderr
    without parsing.
    """
    global filter_till_no_more
    global traceback_seen

    if args.no_logging_wrap:
        print(log, file=sys.stderr, end="")  # noqa
        return
    # logger.debug(f"got log {log}")

    log = log.rstrip()
    message = None

    # Parse log line using regex patterns to extract components
    while True:
        # Check for timestamp pattern first
        m1 = re.search(regex1, log)
        if not m1:
            break

        date = log[: m1.end(1)]
        m = re.search(regex0, log)

        if m:
            # Handle format: "2025-11-09 15:52:21.817 UTC [INFO] QueryExecutor_0 - Message"
            rest = log[m.end() :]
            level = log[m.start(1) : m.end(1)]
            m = re.search(regex2, rest)
            if not m:
                print(f"regex2 fails {regex2}, {rest}")  # noqa
                break
            category = rest[: m.start()].rstrip()
            message = rest[m.end() :]
            break
        else:
            # Handle format: "2025-11-24 15:05:53.123 INFO MainThread Message"
            rest = log[m1.end() :]
            m = re.search(regex3, rest)
            if not m:
                print(f"regex3 fails {regex3}, {rest}")  # noqa
                break
            level = rest[: m.start()].rstrip()
            rest = rest[m.end() :]
            m = re.search(regex4, rest)
            if not m:
                print(f"regex4 fails {regex4}, {rest}")  # noqa
                break
            category = rest[: m.start()].rstrip()
            message = rest[m.end() :]
            break

    # Handle logs that don't match expected format
    if message is None:
        # Track Python tracebacks to preserve multi-line error output
        if "Traceback" in log:
            traceback_seen = True
        # Skip indented lines unless part of a traceback
        if not traceback_seen and re.match(r"^[\t ]+", log):
            return
        # Filter out verbose Azure SDK HTTP logs
        if (
            log.startswith("Request ")
            or log.startswith("Response ")
            or log.startswith("No body was attached to the request")
            or log.startswith("A body is sent ")
        ):
            return
        logger.info("(log without format) " + log)
        return
    else:
        # Downgrade verbose Azure HTTP success messages to DEBUG
        if (
            message.startswith("Response status: 20")
            or message.startswith("Request URL:")
            or message.startswith("Using Azure DefaultCredentials to ")
        ):
            level = "DEBUG"

        # Forward parsed log to logger with original timestamp
        levelno = logging.getLevelName(level)  # type: ignore
        if logger.level > levelno:
            return
        record = logging.makeLogRecord({"name": category, "levelname": level, "levelno": levelno, "msg": message})  # type: ignore
        # Parse timestamp: remove " UTC" suffix and replace space with T for ISO format
        date_str = date.rstrip(" UTC").replace(" ", "T")
        dt = datetime.datetime.fromisoformat(date_str)
        record.created = dt.replace(tzinfo=datetime.UTC).timestamp()
        logger.handle(record)


def wait_on(env_var):
    """Wait for a specified duration if environment variable is set.

    Parameters
    ----------
    env_var : str
        Name of environment variable containing wait duration in seconds.

    Notes
    -----
    Used for debugging and testing, particularly POST_WAIT and ERR_WAIT.
    """
    if env_var in os.environ:
        val = int(os.environ[env_var])
        logger.warning(f"found {env_var}={val}. Waiting {val} seconds")
        time.sleep(val)
        logger.info(f"Done sleeping {val} seconds")


def handler_stop_signals(signum, frame):
    """Handle SIGINT and SIGTERM signals.

    Gracefully terminates the child extractor process and exits with code 2.

    Parameters
    ----------
    signum : int
        Signal number.
    frame : frame
        Current stack frame.

    Notes
    -----
    Attempts graceful termination first, then kills the process if it
    doesn't respond within 5 seconds.
    """
    logger.error(f"process interrupted by signal {signum} (redeployment might be the cause)")
    if process_to_signal is not None:
        status = process_to_signal.terminate()
        logger.info(f"propagating signal {signum} to child process")
        try:
            status = process_to_signal.wait(timeout=5)
            logger.info(f"child process exited {status}")
        except subprocess.TimeoutExpired:
            logger.warning("child process not answering, killing it")
            process_to_signal.kill()
    app_metrics.logAppMetric("extractor failure", 1)
    sys.exit(2)


def run():
    """Main execution function for the extractor wrapper.

    Orchestrates the complete extraction process:
    1. Parse command-line arguments
    2. Setup logging infrastructure
    3. Download configuration if needed
    4. Parse and process configuration
    5. Execute the extractor program
    6. Parse and forward extractor logs

    Notes
    -----
    Exits with code 1 on failure.
    Logs metrics for extractor start, success, and failure.
    """
    global newConfigPath
    global args
    try:
        args = parse_args()
        setup_logs()
        download_config_if_needed()
        config = parse_config()

        app_metrics.logAppMetric("extractor start", 1)
        signal.signal(signal.SIGINT, handler_stop_signals)
        signal.signal(signal.SIGTERM, handler_stop_signals)


        # run extractor
        logger.info("now launching extractor")
        for log in execute([args.extractor_program, newConfigPath]):
            doParseLog(log)

        logger.info("extractor completed")
        wait_on("POST_WAIT")
        app_metrics.logAppMetric("extractor success", 1)
    except Exception as e:
        logger.error("process failed", exc_info=e)
        wait_on("ERR_WAIT")
        app_metrics.logAppMetric("extractor failure", 1)
        sys.exit(1)


run()
