"""Shim for older pip/setuptools that cannot read pyproject metadata. Config lives there."""

from setuptools import find_packages, setup

setup(package_dir={"": "src"}, packages=find_packages("src"))
