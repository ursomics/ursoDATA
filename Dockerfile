# All open-source backends + R/Seurat v5.
FROM mambaorg/micromamba:1.5
COPY --chown=$MAMBA_USER:$MAMBA_USER environment-full.yml /tmp/environment.yml
COPY --chown=$MAMBA_USER:$MAMBA_USER . /opt/ursodata
WORKDIR /opt/ursodata
RUN sed -i 's#-e \.#-e /opt/ursodata#' /tmp/environment.yml && micromamba install -y -n base -f /tmp/environment.yml && micromamba clean -a -y
ENV URSO_REF_DIR=/refs
VOLUME ["/refs", "/data"]
EXPOSE 8765
# Web UI on http://localhost:8765/?token=...   (docker run -p 8765:8765 -v $PWD:/data -v urso_refs:/refs ursodata)
CMD ["ud", "web", "--host", "0.0.0.0", "--port", "8765"]
