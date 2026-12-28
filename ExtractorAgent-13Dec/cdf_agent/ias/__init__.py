"""IAS agents. Three commands, each in its own file.

    python -m ias.image_agent    one image pull request
    python -m ias.config_agent   one DEV configuration pull request
    python -m ias.master         image agent, then configuration agent

images.py and config.py in this package are the repository changes those commands make.
agent.py and the toolkit package are the Toolkit extractor. They are not part of this package.
"""
