#!/bin/bash
# Category 5: agent mode (ai agent). The stub answers with scripted agent turns, so a test drives
# the agent loop (tool call -> tool result -> final answer) and checks what the CLI sent at each
# step. Runs happen in their own work folder.
#
# Both response formats are tested: every test runs once per format in AGENT_FORMATS (default
# "plain xml"), with AGENT_RESPONSE_FORMAT set to it in the isolated home's config.json, and the
# stub answers in that format (AGENT_FORMAT).

# agent_turn_final TEXT : an agent turn that answers the user and ends the run.
function agent_turn_final() {
    if [ "$AGENT_FORMAT" = "xml" ]; then
        cat <<EOF
<response>
  <thought><![CDATA[Answer the user.]]></thought>
  <manifest><phase>Done</phase><current_priority>Answer</current_priority></manifest>
  <notes><![CDATA[NOTES_MARKER]]></notes>
  <action>
    <tool_name>null</tool_name>
    <tool_parameters></tool_parameters>
    <agent_target>USER</agent_target>
  </action>
  <response_to_user><![CDATA[$1]]></response_to_user>
</response>
EOF
    else
        cat <<EOF
____@thought
Answer the user.
____@manifest
PHASE: Done
PRIORITY: Answer
____@notes
NOTES_MARKER
____@TARGET
USER
____@response
$1
EOF
    fi
}

# agent_turn_tool TOOL PARAM VALUE : an agent turn that calls TOOL with one parameter.
function agent_turn_tool() {
    if [ "$AGENT_FORMAT" = "xml" ]; then
        cat <<EOF
<response>
  <thought><![CDATA[Call $1.]]></thought>
  <manifest><phase>Discovery</phase><current_priority>Use $1</current_priority></manifest>
  <notes><![CDATA[calling $1]]></notes>
  <action>
    <tool_name>$1</tool_name>
    <tool_parameters><$2>$3</$2></tool_parameters>
    <agent_target>SELF</agent_target>
  </action>
  <response_to_user><![CDATA[Using $1]]></response_to_user>
</response>
EOF
    else
        cat <<EOF
____@thought
Call $1.
____@manifest
PHASE: Discovery
PRIORITY: Use $1
____@notes
calling $1
____@TARGET
SELF
____@response
Using $1
____@tool: $1
INTENT: Use $1
ARGS:
  $2: "$3"
EOF
    fi
}

# agent_cli TERMINAL_FILE ARGS... : runs "ai agent ARGS" in the work folder.
function agent_cli() {
    local term_out="$1"; shift
    local repo
    repo=$(pwd)
    mkdir -p "$AGENT_WORK"
    echo -e "   ${YELLOW}[EXEC]${NC} (cd work) ai agent $*"
    set +e
    (cd "$AGENT_WORK" && AI_ASSISTANT_DIRECTORY="$STUB_HOME" timeout 180 "$repo/run.sh" -dc -md "$STUB_MODEL" agent "$@") > "$term_out" 2>&1
    local code=$?
    set -e
    return $code
}

# The agent's input is one user message holding "<context>{...}</context>".
AGENT_INPUT="next(m['content'] for m in reversed(r['messages']) if m['role'] == 'user')"

function test_agent_answers() {
    stub_reset
    stub_reply_always "$(agent_turn_final AGENT_DONE_MARKER)"
    local term="$STUB_ROOT/term.txt" code=0
    agent_cli "$term" -m "AGENT_OBJECTIVE_1" || code=$?
    expect_exit_ok "$code" "$term" || return 1
    expect "one model turn for a direct answer" "len(reqs) == 1" || return 1
    expect "the objective reaches the agent" "\"'objective': 'AGENT_OBJECTIVE_1'\" in $AGENT_INPUT" || return 1
    expect "the agent gets its system prompt" "len(r.get('system_prompt_content') or '') > 100" || return 1
    if [ "$AGENT_FORMAT" = "xml" ]; then
        expect "the system prompt has the XML output rules" "'<response>' in r['system_prompt_content'] and '____@TARGET' not in r['system_prompt_content']" || return 1
    else
        expect "the system prompt has the plain output rules" "'____@TARGET' in r['system_prompt_content'] and '<response>' not in r['system_prompt_content']" || return 1
    fi
    expect_text "$term" "AGENT_DONE_MARKER" "the answer is printed" || return 1
}

function test_agent_tool_call() {
    stub_reset
    local term="$STUB_ROOT/term.txt" code=0
    mkdir -p "$AGENT_WORK"
    printf 'WORK_FILE_MARKER\n' > "$AGENT_WORK/notes.txt"
    stub_reply_next "$(agent_turn_tool read_file path @ROOT/notes.txt)"
    stub_reply_always "$(agent_turn_final AGENT_DONE_MARKER)"
    agent_cli "$term" -m "read the notes" || code=$?
    expect_exit_ok "$code" "$term" || return 1
    expect "two model turns: the tool call, then the answer" "len(reqs) == 2" || return 1
    expect "the 1st turn has not seen the file" "'WORK_FILE_MARKER' not in json.dumps(reqs[0])" || return 1
    expect "the tool result reaches the 2nd turn" "'WORK_FILE_MARKER' in $AGENT_INPUT" || return 1
    expect "the tool result is a success" "\"'status': 'SUCCESS'\" in $AGENT_INPUT" || return 1
    expect "the notes of the 1st turn are carried over" "\"'agent_notes': 'calling read_file'\" in $AGENT_INPUT" || return 1
    expect_text "$term" "AGENT_DONE_MARKER" "the final answer is printed" || return 1
}

function test_agent_session() {
    stub_reset
    stub_reply_always "$(agent_turn_final FIRST_ANSWER_MARKER)"
    local term="$STUB_ROOT/term.txt" code=0 session="cli-tests-$AGENT_FORMAT-$$"
    agent_cli "$term" --session-id "$session" -m "FIRST_OBJECTIVE" || code=$?
    expect_exit_ok "$code" "$term" || return 1
    stub_reset
    stub_reply_always "$(agent_turn_final SECOND_ANSWER_MARKER)"
    agent_cli "$term" --session-id "$session" -m "SECOND_OBJECTIVE" || code=$?
    expect_exit_ok "$code" "$term" || return 1
    expect "the 2nd run carries the 1st objective" "'FIRST_OBJECTIVE' in $AGENT_INPUT" || return 1
    expect "the 2nd run carries the 1st answer" "'FIRST_ANSWER_MARKER' in $AGENT_INPUT" || return 1
    expect "the 2nd run's objective is the new one" "\"'objective': 'SECOND_OBJECTIVE'\" in $AGENT_INPUT" || return 1
    stub_reset
    stub_reply_always "$(agent_turn_final THIRD_ANSWER_MARKER)"
    agent_cli "$term" --resume "$session" -m "THIRD_OBJECTIVE" || code=$?
    expect_exit_ok "$code" "$term" || return 1
    expect "--resume continues the same session" "'SECOND_ANSWER_MARKER' in $AGENT_INPUT" || return 1
    stub_reset
    stub_reply_always "$(agent_turn_final OTHER_ANSWER)"
    agent_cli "$term" --session-id "other-$session" -m "OTHER_OBJECTIVE" || code=$?
    expect_exit_ok "$code" "$term" || return 1
    # Long-term memory (episodes) is shared on purpose; the conversation itself is not.
    expect "another session id starts with no conversation history" "\"'conversation_history': []\" in $AGENT_INPUT" || return 1
}

function test_agent_permission_denied_without_terminal() {
    stub_reset
    local term="$STUB_ROOT/term.txt" code=0
    mkdir -p "$AGENT_WORK"
    rm -f "$AGENT_WORK/should_not_exist"
    stub_reply_next "$(agent_turn_tool execute_command command "touch @ROOT/should_not_exist")"
    stub_reply_always "$(agent_turn_final AGENT_DONE_MARKER)"
    agent_cli "$term" -m "run a command" < /dev/null || code=$?
    expect_exit_ok "$code" "$term" || return 1
    expect_text "$term" "denied: no terminal to ask for permission" "a gated tool is denied when no one can approve it" || return 1
    if [ -e "$AGENT_WORK/should_not_exist" ]; then
        echo -e "      -> ${RED}❌ FAILED: the denied command ran anyway${NC}"
        return 1
    fi
    echo -e "      -> ${GREEN}Verified: the denied command did not run${NC}"
    TEST_CASES=$((TEST_CASES + 1))
    expect "the agent is told access was denied" "len(reqs) == 2 and 'Access Denied' in $AGENT_INPUT" || return 1
}

function test_agent_full_access() {
    local term="$STUB_ROOT/term.txt" code flag
    mkdir -p "$AGENT_WORK"
    for flag in --full-access --yes; do
        stub_reset; code=0
        rm -f "$AGENT_WORK/created_with_full_access"
        stub_reply_next "$(agent_turn_tool execute_command command "touch @ROOT/created_with_full_access")"
        stub_reply_always "$(agent_turn_final AGENT_DONE_MARKER)"
        agent_cli "$term" "$flag" -m "run a command" < /dev/null || code=$?
        expect_exit_ok "$code" "$term" || return 1
        expect_text "$term" "full access: tools run without asking" "$flag announces full access" || return 1
        expect_text "$term" "denied: no terminal" "$flag asks for no permission" absent || return 1
        if [ ! -e "$AGENT_WORK/created_with_full_access" ]; then
            echo -e "      -> ${RED}❌ FAILED: with $flag the command did not run${NC}"
            return 1
        fi
        echo -e "      -> ${GREEN}Verified: with $flag the gated command ran${NC}"
        TEST_CASES=$((TEST_CASES + 1))
    done
    # enable_mcp_server always asks, even with full access: without a terminal it is denied.
    stub_reset; code=0
    stub_reply_next "$(agent_turn_tool enable_mcp_server name cli-tests-server)"
    stub_reply_always "$(agent_turn_final AGENT_DONE_MARKER)"
    agent_cli "$term" --full-access -m "enable a server" < /dev/null || code=$?
    expect_text "$term" "denied: no terminal" "enable_mcp_server still asks with --full-access" || return 1
}

function test_agent_errors() {
    local term="$STUB_ROOT/term.txt" code
    stub_reset; code=0
    agent_cli "$term" --resume "no-such-session-$$" -m "hi" || code=$?
    expect_code nonzero "$code" "$term" "--resume with an unknown id fails" || return 1
    expect_text "$term" "No agent session matching" "the error names the missing session" || return 1
    expect_no_request "--resume: nothing is sent to the model" || return 1
    stub_reset; code=0
    agent_cli "$term" --pipeline "no_such_pipeline" -m "hi" || code=$?
    expect_code nonzero "$code" "$term" "--pipeline with an unknown name fails" || return 1
    expect_text "$term" "Pipeline config 'no_such_pipeline.json' not found" "the error names the missing pipeline" || return 1
    expect_no_request "--pipeline: nothing is sent to the model" || return 1
}

function test_agent_failure_exit_code() {
    stub_reset
    stub_reply_always "NOT AN AGENT ANSWER"
    local term="$STUB_ROOT/term.txt" code=0
    agent_cli "$term" -m "hi" || code=$?
    expect_code nonzero "$code" "$term" "an agent that never produces valid output fails the command" || return 1
}

function run_category_5() {
    echo -e "\n${GREEN}### Category 5: Agent mode (ai agent) ###${NC}"
    AGENT_WORK="$STUB_ROOT/work"
    local fmt
    for fmt in ${AGENT_FORMATS:-plain xml}; do
        AGENT_FORMAT="$fmt"
        set_home_setting AGENT_RESPONSE_FORMAT "\"$fmt\""
        run_test "Agent Answer [$fmt]" "A direct answer: one turn, the objective sent, the answer printed." test_agent_answers
        run_test "Agent Tool Call [$fmt]" "A tool call runs and its result reaches the next turn." test_agent_tool_call
        run_test "Agent Session (--session-id, --resume) [$fmt]" "A session carries history; --resume continues it; another id starts empty." test_agent_session
        run_test "Agent Permission (no terminal) [$fmt]" "A gated tool (execute_command) is denied without a terminal and does not run." test_agent_permission_denied_without_terminal
        run_test "Agent Full Access (--full-access, --yes) [$fmt]" "Gated tools run without a terminal; enabling an MCP server still asks." test_agent_full_access
        run_test "Agent Failure Exit Code [$fmt]" "A run that ends in an error exits non-zero." test_agent_failure_exit_code
    done
    # Fails before any model turn: the format does not matter.
    run_test "Agent Errors (--resume, --pipeline)" "Unknown session or pipeline fails and sends nothing." test_agent_errors
    set_home_setting AGENT_RESPONSE_FORMAT null
}
