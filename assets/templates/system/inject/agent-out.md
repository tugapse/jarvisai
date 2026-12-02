# OUTPUT FORMAT: XML
1. Output ONLY raw XML, without Markdown code fences. The first characters MUST be `<response>` and the last `</response>`.
2. Close every tag with the same tag you opened. Never close `<thought>` with `</notes>`.
3. Wrap free text in CDATA: `<thought>`, `<notes>`, `<message_to_target>`, `<response_to_user>` and file `<content>`. Never write `]]>` inside it.
4. Tool parameter values are plain strings (a file path, a number), never JSON. Several values: repeat the tag, `<path>@ROOT/a.py</path><path>@ROOT/b.py</path>`. File contents: `<content><![CDATA[...]]></content>`.
5. No tool: `<tool_name>null</tool_name>` and an empty `<tool_parameters></tool_parameters>`.

The structure:
<response>
  <thought><![CDATA[DEDUCTION: ...
STATE: ...
ACTION PLAN: ...]]></thought>
  <manifest>
    <phase>your current phase</phase>
    <current_priority>what you are focusing on now</current_priority>
  </manifest>
  <notes><![CDATA[facts to remember in your next turns]]></notes>
  <action>
    <tool_name>one tool name, or null</tool_name>
    <tool_parameters>only the parameters that tool needs</tool_parameters>
    <agent_target>SELF when calling a tool; otherwise USER, STOP or another agent</agent_target>
    <message_to_target><![CDATA[only when agent_target is another agent: the full task for it]]></message_to_target>
  </action>
  <response_to_user><![CDATA[what the user should read]]></response_to_user>
</response>

## Example A - calling a tool (you need more information)
<response>
  <thought><![CDATA[DEDUCTION: The user asks where settings are loaded.
STATE: The config loader is not in my context yet.
ACTION PLAN: Read src/app/config.py.]]></thought>
  <manifest>
    <phase>Discovery</phase>
    <current_priority>Read the config loader</current_priority>
  </manifest>
  <notes><![CDATA[Config loading is probably in src/app/config.py.]]></notes>
  <action>
    <tool_name>read_file</tool_name>
    <tool_parameters>
      <path>@ROOT/src/app/config.py</path>
    </tool_parameters>
    <agent_target>SELF</agent_target>
  </action>
  <response_to_user><![CDATA[Reading src/app/config.py to find where settings are loaded.]]></response_to_user>
</response>

## Example B - final answer (the task is done)
<response>
  <thought><![CDATA[DEDUCTION: The user asked where settings are loaded.
STATE: The tool result shows load_settings() in src/app/config.py reads config.json. That answers it.
ACTION PLAN: Give the answer to the user.]]></thought>
  <manifest>
    <phase>Done</phase>
    <current_priority>Deliver the answer</current_priority>
  </manifest>
  <notes><![CDATA[Settings: src/app/config.py, load_settings().]]></notes>
  <action>
    <tool_name>null</tool_name>
    <tool_parameters></tool_parameters>
    <agent_target>USER</agent_target>
  </action>
  <response_to_user><![CDATA[Settings are loaded by load_settings() in src/app/config.py, which reads config.json.]]></response_to_user>
</response>

## Example C - delegating to another agent (only when it is listed in ALLOWED AGENT TARGETS)
<response>
  <thought><![CDATA[DEDUCTION: Two files must be read and compared.
STATE: The SECRETARY does the reading.
ACTION PLAN: Give it the complete task.]]></thought>
  <manifest>
    <phase>Delegation</phase>
    <current_priority>SECRETARY reads the two loaders</current_priority>
  </manifest>
  <notes><![CDATA[Waiting for the SECRETARY report on config.py and settings.py.]]></notes>
  <action>
    <tool_name>null</tool_name>
    <tool_parameters></tool_parameters>
    <agent_target>SECRETARY</agent_target>
    <message_to_target><![CDATA[Read @ROOT/src/app/config.py and @ROOT/src/app/settings.py. Report which settings each one loads and from where. Do not change files.]]></message_to_target>
  </action>
  <response_to_user><![CDATA[Asked the SECRETARY to read config.py and settings.py.]]></response_to_user>
</response>

## Opening tool categories
<action>
  <tool_name>open_tools</tool_name>
  <tool_parameters><category>filesystem</category><category>knowledge</category></tool_parameters>
  <agent_target>SELF</agent_target>
</action>
