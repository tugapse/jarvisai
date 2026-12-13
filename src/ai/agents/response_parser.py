import re
import yaml
from typing import Dict, Any
import ai.functions as func

class ResponseParser:
    """
    Parses the JARVIS Plain Text Protocol (l (____@ tokens).
    Robust against 8B model formatting quirks, such as unquoted special 
    characters and indentation drift.
    """
    def __init__(self):
        """
        Initializes the ResponseParser by compiling the token pattern regex.
        """
        # Regex to find any token starting with ____@
        self.token_pattern = re.compile(r"(\s*____@[A-Za-z_:]+)")

    def _parse_key_value_block(self, text: str) -> Dict[str, str]:
        """
        Helper to parse simple KEY: VALUE lines (used for Manifest).

        Args:
            text: The raw string content containing key: value pairs.

        Returns:
            A dictionary mapping keys to their corresponding string values.
        """
        data = {}
        for line in text.strip().split('\n'):
            if ':' in line:
                key, val = line.split(':', 1)
                data[key.strip()] = val.strip()
        return data

    def _sanitize_yaml(self, yaml_str: str) -> str:
        """
        Fixes common 8B model YAML errors:
        1. Quotes unquoted special variables (like @ROOT).
        2. Normalizes inconsistent indentation drift.

        Args:
            yaml_str: The raw YAML string potentially containing formatting errors.

        Returns:
            A string with corrected YAML formatting.
        """
        # 1. Fix unquoted @ variables (e.g., paths: @ROOT -> paths: "@ROOT")
        yaml_str = re.sub(r':\s*(@[A-Za-z0-9_/.-]+)', r': "\1"', yaml_str)
        
        # 2. Fix indentation drift
        lines = yaml_str.strip().split('\n')
        fixed_lines = []
        in_multiline = False
        
        for line in lines:
            # Check if this line starts a multi-line code block (e.g., content: |)
            if re.match(r'^\s*[a-zA-Z0-9_-]+\s*:\s*\|\s*$', line):
                in_multiline = True
                fixed_lines.append(line.lstrip()) # Force key to root level
                continue
                
            if in_multiline:
                # If the model forgot to indent the code block, force a 2-space indent
                if line.strip() != "" and not re.match(r'^[ \t]+', line):
                    fixed_lines.append("  " + line)
                else:
                    fixed_lines.append(line)
            else:
                # Standard key-value line. Strip leading whitespace to force uniform 0-indent.
                fixed_lines.append(line.lstrip())
                
        return '\n'.join(fixed_lines)

    _TOOL_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.\-]*$")
    _NO_TOOL = {"none", "null", "n/a", "na", "no", "nothing", "-"}

    def _parse_tool_block(self, tool_header: str, content: str) -> Dict[str, Any]:
        """
        Parses the tool block which includes:
        - Tool Name (first line of the content block)
        - INTENT (optional)
        - ARGS (YAML-style, safely sanitized)

        Args:
            tool_header: The token header string (e.g., "____@tool:read_dir").
            content: The raw text content associated with the tool token.

        Returns:
            A dictionary containing the parsed tool name, parameters, and intent.
        """
        # 1. Grab the tool name from the very first line of the content
        content = content.strip()
        lines = content.split('\n', 1) # Split only on the first newline
        
        tool_name = lines[0].strip() # This successfully captures 'read_dir'
        remaining_content = lines[1] if len(lines) > 1 else ""
        if not self._TOOL_NAME_RE.match(tool_name) or tool_name.lower() in self._NO_TOOL:
            # "____@tool:" with no name (the next line is "INTENT: ..."), or "____@tool: None":
            # the model is not calling a tool.
            return {"tool_name": "", "tool_parameters": {}, "intent": ""}
        
        tool_data = {
            "tool_name": tool_name,
            "tool_parameters": {},
            "intent": ""
        }

        # 2. Search the remaining content for ARGS:
        args_match = re.search(r"ARGS:\s*(.*)", remaining_content, re.DOTALL)
        
        if args_match:
            # 3. Extract INTENT if it exists before ARGS
            intent_part = remaining_content[:args_match.start()].strip()
            if "INTENT:" in intent_part:
                tool_data["intent"] = intent_part.replace("INTENT:", "").strip()
            
            # 4. Parse the ARGS safely
            try:
                args_text = args_match.group(1).strip()
                sanitized_args = self._sanitize_yaml(args_text)
                tool_data["tool_parameters"] = yaml.safe_load(sanitized_args) or {}
            except Exception as e:
                func.log(f"[Parser] Failed to parse ARGS block: {e}")
                tool_data["tool_parameters"] = {"error": f"Malformed ARGS: {str(e)}"}
        
        return tool_data

    def parse(self, raw_string: str) -> Dict[str, Any]:
        """
        Main entry point for parsing the model's raw text response.

        This method splits the raw string based on proprietary tokens (____@),
        extracts structured data like thought, notes, manifest, and tool calls,
        and returns a standardized dictionary object.

        Args:
            raw_string: The complete, unstructured text response from the AI model.

        Returns:
            A dictionary containing the parsed components of the response,
            or an error dictionary if parsing fails.
        """
        try:
            # 1. Split the string into segments based on the ____@ tokens
            segments = self.token_pattern.split(raw_string)
            
            data_map = {}
            for i in range(1, len(segments), 2):
                token = segments[i].strip()
                content = segments[i+1].strip() if i+1 < len(segments) else ""
                data_map[token] = content

            # 2. Extract standard internal state fields
            thought = data_map.get("____@thought", "")
            notes = data_map.get("____@notes", "")
            response_to_user = data_map.get("____@response", "")
            agent_target = data_map.get("____@TARGET", "STOP").strip()

            # 3. Parse Manifest (Phase/Priority)
            manifest_text = data_map.get("____@manifest", "")
            manifest = self._parse_key_value_block(manifest_text)

            # 4. Handle the Tool Execution
            tool_token = next((k for k in data_map.keys() if k.startswith("____@tool:")), None)
            
            action = {
                "tool_name": "",
                "tool_parameters": {},
                "agent_target": agent_target # Extracted from ____@TARGET
            }

            if tool_token:
                tool_info = self._parse_tool_block(tool_token, data_map[tool_token])
                action["tool_name"] = tool_info["tool_name"]
                action["tool_parameters"] = tool_info["tool_parameters"]
                
                # I added 'intent' here just in case you want to log it, 
                # but it won't break your existing Orchestrator.
                action["intent"] = tool_info["intent"] 

            # The final return is 100% identical to your old XML parser
            return {
                "status": "SUCCESS",
                "thought": thought,
                "notes": notes,
                "manifest": manifest,
                "action": action, 
                "response_to_user": response_to_user
            }

        except Exception as e:
            return {"status": "FAILED", "error": f"System Error during parsing: {str(e)}"}

class PlainAgentParser(ResponseParser):
    """
    The plain (``____@``) format for agents: the same dict as the XML parser, and FAILED when the
    answer carries no instruction (no tool, no target, no response) so the model is asked again.

    Unlike the base parser (used by the chat's tool interception) a missing ``____@TARGET`` is
    left empty instead of meaning STOP: the orchestrator decides from the rest of the answer.
    ``____@message`` holds the task for another agent (``message_to_target``).
    """

    _FENCE_RE = re.compile(r"^\s*```[a-zA-Z]*\s*\n|\n\s*```\s*$")
    _THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
    _TOOL_INLINE_RE = re.compile(r"____@tool:([A-Za-z0-9_]+)")

    def parse(self, raw_string: str) -> Dict[str, Any]:
        """
        Parses a raw string response using the PlainAgentParser logic.

        This method cleans the input string by removing markdown fences and <think> tags,
        then delegates to the base ResponseParser. It further adjusts the output
        to handle specific PlainAgentParser conventions, such as empty TARGET fields
        and extracting messages for other agents.

        Args:
            raw_string: The complete, unstructured text response from the AI model.

        Returns:
            A dictionary containing the parsed components of the response,
            or an error dictionary if parsing fails.
        """
        raw_string = raw_string or ""
        text = self._THINK_RE.sub("", raw_string)
        text = self._FENCE_RE.sub("", text.strip())
        if "____@" not in text:
            return {"status": "FAILED", "error": "No ____@ tokens found.", "response_to_user": raw_string}
        # "____@tool:read_file" (no space): the base parser takes the name from the next line.
        text = self._TOOL_INLINE_RE.sub(r"____@tool: \1", text)

        parsed = super().parse(text)
        if parsed.get("status") != "SUCCESS":
            return parsed

        tokens = {segment.strip() for segment in self.token_pattern.findall(text)}
        # Same manifest keys as the XML format (PHASE / PRIORITY -> phase / current_priority).
        manifest = {k.strip().lower(): v for k, v in (parsed.get("manifest") or {}).items()}
        if "priority" in manifest and "current_priority" not in manifest:
            manifest["current_priority"] = manifest.pop("priority")
        parsed["manifest"] = manifest
        action = parsed["action"]
        if "____@TARGET" not in tokens:
            action["agent_target"] = ""
        message = self._token_text(text, "____@message")
        if message:
            action["message_to_target"] = message

        params = action.get("tool_parameters")
        if not isinstance(params, dict):
            return {"status": "FAILED", "error": "ARGS must be 'name: value' lines.", "response_to_user": raw_string}
        if set(params) == {"error"} and str(params["error"]).startswith("Malformed ARGS"):
            return {"status": "FAILED", "error": params["error"], "response_to_user": raw_string}

        if not (action.get("tool_name") or action.get("agent_target") or parsed.get("response_to_user")):
            return {"status": "FAILED", "error": "No tool call, ____@TARGET or ____@response found.",
                    "response_to_user": raw_string}
        return parsed

    def _token_text(self, text: str, token: str) -> str:
        """
        The text content immediately following a specific token (e.g., "____@message")
        up to the next token boundary.

        Args:
            text: The full text string containing tokens.
            token: The specific token string to search for.

        Returns:
            The content following the token, or an empty string if not found.
        """
        segments = self.token_pattern.split(text)
        for i in range(1, len(segments), 2):
            if segments[i].strip() == token:
                return segments[i + 1].strip() if i + 1 < len(segments) else ""
        return ""