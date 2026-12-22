from setuptools import setup, find_packages

setup(
    name="videodownloader",
    version="1.2.3",
    description="Gestionnaire de téléchargements multiplateforme inspiré d'IDM, basé sur aria2 avec détecteur de vidéo.",
    author="Ando RAZAFINANDRASANA",
    packages=find_packages(),
    entry_points={
        "console_scripts": [
            "videodownloader=backend.main:main",
        ],
    },
    python_requires=">=3.8",
    install_requires=[],
    license="GPL-3.0-or-later",
    classifiers=[
        "Programming Language :: Python :: 3",
        "Operating System :: OS Independent",
    ],
)
