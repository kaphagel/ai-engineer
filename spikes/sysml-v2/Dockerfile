# Spike P0-1: SysML v2 pilot implementation (Jupyter kernel) for headless validation. Throw-away (ADR-0008).
FROM condaforge/miniforge3:latest
ARG SYSML_VERSION=0.63.1
RUN mamba create -y -n sysml -c conda-forge "jupyter-sysml-kernel=${SYSML_VERSION}" "openjdk=21" \
        nbconvert nbformat python=3.12 graphviz \
    && mamba clean -afy
ENV PATH=/opt/conda/envs/sysml/bin:$PATH
WORKDIR /work
