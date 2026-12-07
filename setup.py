from setuptools import setup, find_packages

setup(
    name='obsidian-powertool',
    version='0.3.0',
    packages=find_packages(),
    install_requires=['PyYAML>=6.0', 'anyascii>=0.3'],
    extras_require={
        'test': ['pytest>=7.0'],
    },
    entry_points={
        'console_scripts': [
            'obsidian-powertool=obsidian_powertool.cli:main',
            # Hooks and scripts written for the tool's former name keep running.
            'obsidian-md-converter=obsidian_powertool.cli:former_main',
        ],
    },
    python_requires='>=3.10',
)
