"""
Configuration file for the Sphinx documentation builder.

For the full list of built-in configuration values, see the documentation:
https://www.sphinx-doc.org/en/master/usage/configuration.html
"""

import os
import sys
import django

# -- Path setup --------------------------------------------------------------
# Add the project root to sys.path so Sphinx can import the news app.
sys.path.insert(0, os.path.abspath('..'))

# -- Django setup -----------------------------------------------------------
# Configure Django settings so that autodoc can import models and views.
os.environ['DJANGO_SETTINGS_MODULE'] = 'news_app.settings'
django.setup()

# -- Project information -----------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#project-information

project = 'News App'
copyright = '2026, Siyabonga'
author = 'Siyabonga'
release = '1.0.0'

# -- General configuration ---------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#general-configuration

extensions = [
    'sphinx.ext.autodoc',
    'sphinx.ext.viewcode',
    'sphinx.ext.napoleon',
]

# Show members in the same order as in the source code.
autodoc_member_order = 'bysource'

# Render "Attributes:" sections in docstrings as a field list. Without this,
# Django model fields are documented twice (once from the docstring and once
# by autodoc), which produces "duplicate object description" warnings.
napoleon_use_ivar = True

templates_path = ['_templates']
exclude_patterns = ['_build', 'Thumbs.db', '.DS_Store']

# -- Options for HTML output -------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#options-for-html-output

html_theme = 'sphinx_rtd_theme'
html_static_path = ['_static']
