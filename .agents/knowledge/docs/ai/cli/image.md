# Image Generation CLI (`src/ai/cli/image.py`)

This file handles the command-line interface for generating images using the Brain Server's image models via the `ai image` command.

## Look here to
- How do I list all available image models on the Brain Server?
- How do I specify a custom server URL or port for image generation?
- What are the required arguments (prompt, output file, model name) for generating an image?
- How can I force image generation even if the chat model is currently busy?
- Where is the logic to determine the output file names when generating multiple images?

## Not here
- The core logic for image model configuration is detailed in the model definitions (see `ai/services/local_server.md` for server discovery).
- The structure of the request body sent to the server is built here, but the server's expected response structure is external to this file.
- The definition of the `Color` constants used for output formatting is in [ai/color.md](/ai/color.md).

## How it works
### Listing Image Models
1. The `image_command` function is called, checking if `args.image_command` is true.
2. If `args.image_list` is true, `server_endpoint(args.image_server)` resolves the target server URL.
3. `_call("GET", f"{endpoint}/api/v1/images/models")` retrieves the list of models.
4. The models are iterated over, and their keys and names are printed using `ai.color.Color`.

### Generating Images
1. The `image_command` function is called, checking if `args.image_command` is true.
2. If `args.image_prompt` is missing, an error is raised and the process exits.
3. `server_endpoint(args.image_server)` resolves the target server URL.
4. `build_request(args)` constructs the request body dictionary from CLI arguments.
5. `_call("POST", f"{endpoint}/api/v1/images/generations", build_request(args), GENERATE_TIMEOUT)` sends the generation request, potentially timing out after 1800.0 seconds.
6. Upon success, `output_paths(args.image_output, len(images), time.strftime("%Y%m%d-%H%M%S"))` generates the list of output file paths.
7. The code iterates through the returned images and paths, decoding the base64 data and writing the PNG to disk.
8. Final statistics (model, dimensions, timings) are printed to standard output.

## Changing it
### Changing the Image Generation Timeout
1. Modify the `GENERATE_TIMEOUT` constant at the top of the file.
2. This affects the timeout used in the `_call` function when POSTing to the generation endpoint.

### Modifying Output File Naming Convention
1. Update the `output_paths` function.
2. This function uses `os.path.splitext` and string formatting to generate filenames based on the provided `--output` and the number of images (`-n`).

## Contracts & pitfalls
- The `_call` function assumes that if the HTTP status code is 404 and no JSON detail is present, the server lacks image generation capability.
- The `image_command` relies on `server_endpoint` to correctly resolve the target server, falling back to local server discovery if `--server` is not provided.
- The image generation process is blocking, as the first request downloads and loads the model, which can take up to `GENERATE_TIMEOUT` seconds.
- The `build_request` function filters out `None` values from the arguments, meaning missing optional arguments are not sent to the server.

## Configuration
No configuration.
