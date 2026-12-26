from setuptools import setup, find_packages

setup(
   name="deploy",
   version="1.0",
   license="AGPL-3.0-or-later",
   description="Tool for deploy services using kubernetes",
   author="Andrii Bohomolov",
   packages=find_packages(),
   package_data={"deploy": ["templates/*.yml", "templates/*.json", "templates/*.sh", "templates/*.service"]},
   scripts=[
      "scripts/d"
   ],
   install_requires=[
      "paramiko>=5.1",
      "docopt==0.6.2",
      "PyYAML>=6.0",
      "Jinja2>=3.1",
   ],
)