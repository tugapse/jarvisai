"""
Image generation: diffusion models (Z-Image, FLUX.2 klein...) run by stable-diffusion.cpp.

The Brain Server owns the GPU. An image model and the LLM never share it: the hub unloads one
before it loads the other (see BrainHub.generate_image). The model itself runs in a child process
(sd_worker), so unloading it frees every byte of VRAM and a crash in the C++ code never takes the
server down.
"""
