import logging
import os
import re
import datetime
import json
import uuid

magicMarkerStart = "*!APPMETRICSTART!*"
magicMarkerEnd = "*!APPMETRICEND!*"

logger = logging.getLogger("APPMETRICS")


def init_logging(to_file=False):
    """Initialize logging configuration.

    Parameters
    ----------
    to_file : bool, optional
        If True, log to 'sample.log' file in addition to console (default: False)

    """
    logging.basicConfig(level=logging.WARNING)
    if to_file:
        fh = logging.FileHandler("sample.log")
        fh.setLevel(logging.DEBUG)
        logging.getLogger().addHandler(fh)


appContext = None


def getEnvironment(envvar, description, optional=False, err_list=None):
    """Get environment variable value with error tracking.

    Parameters
    ----------
    envvar : str
        Environment variable name to retrieve
    description : str
        Human-readable description of the variable purpose
    optional : bool, optional
        If False, missing variable is treated as error (default: False)
    err_list : list | None, optional
        List to append error messages to if variable is missing (default: None)

    Returns
    -------
    str | None
        Environment variable value, or None if not set

    """
    value = os.environ.get(envvar)
    if value:
        return value
    if optional:
        logger.debug(f"No environment variable {envvar} defined ({description})")
    else:
        message = f"Mandatory  environment variable {envvar} missing ({description})"
        logger.error(message)
        err_list.append(message)
    return None


def initAppMetricContext():
    """Initialize application metrics context from environment variables.

    Reads APP_BRANCH, APP_ENVIRONMENT, APP_BUSINESS_APP, APP_COMPONENT,
    APP_SUBCOMPONENT (required) and APP_SITE, APP_LOCATION (optional)
    environment variables.

    Returns
    -------
    list[str]
        List of error messages for missing required environment variables

    """
    global appContext
    err_list = []
    branch = getEnvironment("APP_BRANCH", "Total Branch", err_list=err_list)
    env = getEnvironment("APP_ENVIRONMENT", "run environment for this application", err_list=err_list)
    ba = getEnvironment("APP_BUSINESS_APP", "businness application", err_list=err_list)
    site = getEnvironment("APP_SITE", "site for this component", optional=True)
    location = getEnvironment("APP_LOCATION", "location for this component", optional=True)
    component = getEnvironment("APP_COMPONENT", "software component for this application", err_list=err_list)
    subcomponent = getEnvironment("APP_SUBCOMPONENT", "software sub-component for this application", err_list=err_list)

    appContext = {"run_id": str(uuid.uuid4()), "branch": branch, "environment": env, "business_app": ba, "component": component}
    if site:
        appContext["site"] = site
    if location:
        appContext["location"] = location
    if subcomponent:
        appContext["subcomponent"] = subcomponent
    logger.debug(f"APPMETRICS setup with {appContext}")
    return err_list


def logAppMetric(name, value, dt=None, tags={}):
    """Log an application metric with context information.

    Parameters
    ----------
    name : str
        Metric name
    value : float
        Metric value
    dt : datetime.datetime | None, optional
        Timestamp for the metric. If None, uses current UTC time (default: None)
    tags : dict, optional
        Additional tags/metadata for the metric (default: {})

    Raises
    ------
    Exception
        If application context initialization fails

    """
    global appContext
    global logger
    logger.setLevel(logging.INFO)
    if appContext is None:
        err_list = initAppMetricContext()
        if err_list:
            raise Exception(f"setup is incorrect")
    if dt is None:
        dt = datetime.datetime.now(datetime.timezone.utc)
    else:
        dt = dt.astimezone(datetime.timezone.utc)
    appMessage = appContext.copy()
    appMessage["metricname"] = name
    appMessage["datetime"] = dt.isoformat()
    appMessage["value"] = value
    if tags:
        appMessage["tags"] = tags
    appMessageStr = json.dumps(appMessage)
    logger.info(f"{magicMarkerStart}{appMessageStr}{magicMarkerEnd}", extra={"metricname": name})


def produce_logs():
    """Test function to produce sample metric logs to file."""
    init_logging(to_file=True)
    os.environ["APP_BRANCH"] = "EP"
    os.environ["APP_ENVIRONMENT"] = "dev"
    os.environ["APP_BUSINESS_APP"] = "DataSquad"
    os.environ["APP_COMPONENT"] = "azure function"

    logAppMetric("INGESTED_FILES", 10.0, dt=None, tags={})
    logAppMetric("INGESTED_FILES", 10.0, dt=datetime.datetime.now() - datetime.timedelta(days=1), tags={"APP_LOCATION": "HQ"})


def parse_logs():
    """Test function to parse metric logs from sample.log file."""
    init_logging()
    logger.setLevel(logging.INFO)
    regex = re.compile(re.escape(magicMarkerStart) + r"(.*)" + re.escape(magicMarkerEnd))
    with open("sample.log", "r") as logfile:
        for line in logfile:
            m = re.search(regex, line)
            if m:
                appMessageStr = m.group(1)
                try:
                    appMessage = json.loads(appMessageStr)
                    logger.info(f"found {appMessage}")
                except Exception as e:
                    logger.warning(f"parse error on {appMessageStr}")


# produce_logs()
# parse_logs()
