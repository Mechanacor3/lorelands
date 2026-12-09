ARG CUDA_RUNTIME=nvcr.io/nvidia/l4t-cuda@sha256:49853e9fe2a0305efa51fcbb3426eea1bca658085f2d26bb40347711434849b1
FROM ghcr.io/nvidia-ai-iot/llama_cpp@sha256:de16bf712e9614ae5fe6e7230c3807cbe6aba94a949a3aaf2294c2aee1b9ccd1 AS build

ARG SD_REV=682da3a5331d58b9b2a42e5374cfef77227441b7
WORKDIR /src
RUN git init && git remote add origin https://github.com/leejet/stable-diffusion.cpp.git \
    && git fetch --depth 1 origin "$SD_REV" && git checkout --detach FETCH_HEAD \
    && git submodule update --init --depth 1 ggml
RUN --mount=type=cache,id=local-imagegen-682da3a-sm87,target=/build,sharing=locked \
    cmake -S . -B /build -G Ninja -DSD_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=87-real \
    -DGGML_NATIVE=OFF -DGGML_CUDA_NCCL=OFF -DSD_OPENSSL=OFF -DSD_WEBP=OFF -DSD_WEBM=OFF \
    -DSD_BUILD_PCH=OFF -DSD_CUDA_CUTLASS_PATH= \
    && cmake --build /build --target sd-cli --parallel 5 \
    && install -D -s /build/bin/sd-cli /out/sd-cli

FROM ${CUDA_RUNTIME}
COPY --from=build /out/sd-cli /usr/local/bin/sd-cli
COPY --from=build /usr/lib/aarch64-linux-gnu/libgomp.so.1.0.0 /usr/lib/aarch64-linux-gnu/libgomp.so.1
ENV NVIDIA_DRIVER_CAPABILITIES=compute,utility
ENTRYPOINT ["/usr/local/bin/sd-cli"]
