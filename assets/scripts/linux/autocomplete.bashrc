#!/usr/bin/env bash
# Bash autocompletion for the 'ai' command (subcommand-based CLI).
# Mirrors the command groups, actions, and options defined in src/ai/cli/.

# Resolve the active AI assistant directory for completion lookups.
__ai_dir() {
    if [[ "${COMP_WORDS[0]:-}" == "ai-dev" ]]; then
        printf '%s\n' "${AI_ASSISTANT_DIRECTORY:-$HOME/Ai-dev}"
    else
        printf '%s\n' "${AI_ASSISTANT_DIRECTORY:-$HOME/Ai}"
    fi
}

# List relative config paths (without extension) from one or more directories.
__ai_list_configs() {
    local ext="$1"
    shift
    local dir f rel
    for dir in "$@"; do
        [[ -d "$dir" ]] || continue
        while IFS= read -r f; do
            rel="${f#"$dir"/}"
            printf '%s\n' "${rel%."$ext"}"
        done < <(find "$dir" -type f -name "*.${ext}" -not -name '.*' 2>/dev/null)
    done | sort -u
}

__ai_models() {
    local d
    d="$(__ai_dir)"
    __ai_list_configs json "$d/user/models" "$d/system/models"
}

__ai_pipelines() {
    local d
    d="$(__ai_dir)"
    __ai_list_configs json "$d/user/pipelines" "$d/system/pipelines"
}

__ai_tasks() {
    local d
    d="$(__ai_dir)"
    __ai_list_configs md "$d/user/task" "$d/system/task"
}

__ai_systems() {
    local d
    d="$(__ai_dir)"
    __ai_list_configs md "$d/user/system-prompt" "$d/system/system-prompt"
}

# Return 0 if the option token consumes the following word as its value.
__ai_opt_takes_value() {
    case "$1" in
        --msg|-m|--model|-md|--system|-s|--system-file|-sf|--task|-t|--task-file|-tf|\
        --output-file|-o|--output|--file|-f|--image|-i|--load-folder|-D|--ext|-e|\
        --print-chat|-p|--resume|-r|--pipeline|-ppl|--session-id|--knowledge|-kb|\
        --url|--language|--threshold|--follow-up|--device|--target|\
        --size|--steps|--cfg|--seed|--negative|-n|--server|\
        --actions|--cell|--height|--ref|--pixels|--palette|--preview|--tolerance|\
        --mode|--only|--files|--max|--export|--remote-project|--project|-P|--top|\
        --out|--to|--kind|-k|--limit|--type|--relay|--modules|--lines|--root)
            return 0
            ;;
        *)
            return 1
            ;;
    esac
}

# Complete option values based on the previous word and current command context.
# Returns 0 when handled, 1 otherwise.
__ai_complete_opt_value() {
    local cmd="$1" sub="$2" prev="$3" cur="$4"

    case "$prev" in
        --model|-md)
            COMPREPLY=( $(compgen -W "$(__ai_models)" -- "$cur") )
            return 0
            ;;
        --system|-s)
            COMPREPLY=( $(compgen -W "$(__ai_systems)" -- "$cur") )
            return 0
            ;;
        --task|-t)
            COMPREPLY=( $(compgen -W "$(__ai_tasks)" -- "$cur") )
            return 0
            ;;
        --pipeline|-ppl)
            COMPREPLY=( $(compgen -W "$(__ai_pipelines)" -- "$cur") )
            return 0
            ;;
        --target)
            if [[ "$cmd" == "voice" ]]; then
                COMPREPLY=( $(compgen -W "chat router" -- "$cur") )
                return 0
            fi
            ;;
        --type)
            if [[ "$cmd" == "models" && "$sub" == "generate" ]]; then
                COMPREPLY=( $(compgen -W "causal_lm seq2seq_lm ollama gguf gemini openai jarvis sd_cpp" -- "$cur") )
                return 0
            fi
            ;;
        --mode)
            if [[ "$cmd" == "knowledge" || "$cmd" == "localize" ]]; then
                COMPREPLY=( $(compgen -W "changed missing all diff" -- "$cur") )
                return 0
            fi
            ;;
        --only)
            if [[ "$cmd" == "knowledge" && "$sub" == "build" ]]; then
                COMPREPLY=( $(compgen -W "docs knowledge symbols" -- "$cur") )
                return 0
            fi
            ;;
        --load-folder|-D|--export|--root)
            _filedir -d
            return 0
            ;;
        --file|-f|--image|-i|--system-file|-sf|--task-file|-tf|--output-file|-o|--output|--print-chat|-p|--ref|--out|--knowledge|-kb)
            if [[ "$cmd" == "service" && "$sub" == "logs" && "$prev" == "-f" ]]; then
                return 1
            fi
            _filedir
            return 0
            ;;
        --msg|-m|--ext|-e|--session-id|--resume|-r|--url|--language|--threshold|--follow-up|--device|\
        --size|--steps|--cfg|--seed|--negative|-n|--server|--actions|--cell|--height|--pixels|\
        --palette|--preview|--tolerance|--files|--max|--remote-project|--project|-P|--top|\
        --to|--kind|-k|--limit|--relay|--modules|--lines)
            return 0
            ;;
    esac
    return 1
}

# Return the option flags for a given command and optional subcommand.
__ai_options_for() {
    local cmd="$1" sub="$2"
    local common="--msg -m --model -md --local --system -s --system-file -sf --task -t --task-file -tf --output-file -o --file -f --image -i --load-folder -D --ext -e --print-chat -p --print-log -pl --print-debug -pdb --no-out -q --no-think-anim -nta --debug-console -dc"

    case "$cmd" in
        "")
            printf '%s\n' "-h --help -v --version --show-logo $common"
            ;;
        agent)
            printf '%s\n' "-h --help --resume -r --pipeline -ppl --session-id --full-access --yes --no-share --knowledge -kb $common"
            ;;
        voice)
            printf '%s\n' "-h --help --url --language --threshold --follow-up --device --no-beep --target --no-tts $common"
            ;;
        image)
            printf '%s\n' "-h --help -o --output --model --size --steps --cfg --seed --negative -n --force --list --server"
            ;;
        sprite)
            printf '%s\n' "-h --help -o --output --single --table --actions --cell --height --mirror --ref --pixels --palette --preview --tolerance --seed --steps --model --force --server"
            ;;
        sessions)
            case "$sub" in
                running) printf '%s\n' "-h --help --json" ;;
                *)       printf '%s\n' "-h --help" ;;
            esac
            ;;
        ps)
            printf '%s\n' "-h --help --json"
            ;;
        knowledge)
            case "$sub" in
                build)  printf '%s\n' "-h --help --model -md --local --mode --only --ext --files --max --force --yes -y --export --no-export" ;;
                sync)   printf '%s\n' "-h --help --pull --push --remote-project --dry-run" ;;
                query)  printf '%s\n' "-h --help $common" ;;
                search) printf '%s\n' "-h --help --project -P --keyword --top -n --json" ;;
                show)   printf '%s\n' "-h --help --project -P --keyword --json" ;;
                links)  printf '%s\n' "-h --help --in --out --project -P --keyword --json" ;;
                doc)    printf '%s\n' "-h --help --project -P --keyword --json" ;;
                symbol) printf '%s\n' "-h --help --project -P --keyword --json" ;;
                shell)  printf '%s\n' "-h --help --project -P --keyword --top -n" ;;
                *)      printf '%s\n' "-h --help" ;;
            esac
            ;;
        localize)
            case "$sub" in
                export)    printf '%s\n' "-h --help --out --to --single --nested --fallback" ;;
                extract)   printf '%s\n' "-h --help --model -md --local --files --max --mode --force --reset" ;;
                inject)    printf '%s\n' "-h --help --model -md --local --files --max --mode --dry-run --diff" ;;
                translate) printf '%s\n' "-h --help --model -md --local --files --max --to" ;;
                *)         printf '%s\n' "-h --help" ;;
            esac
            ;;
        memory)
            case "$sub" in
                list)        printf '%s\n' "-h --help --all -a --kind -k --limit -n" ;;
                search)      printf '%s\n' "-h --help --kind -k" ;;
                forget)      printf '%s\n' "-h --help --delete" ;;
                consolidate) printf '%s\n' "-h --help --dry-run --max --model -md --local" ;;
                *)           printf '%s\n' "-h --help" ;;
            esac
            ;;
        models)
            case "$sub" in
                generate) printf '%s\n' "-h --help --type --force" ;;
                status)   printf '%s\n' "-h --help --server" ;;
                load)     printf '%s\n' "-h --help --force --no-wait --server" ;;
                unload)   printf '%s\n' "-h --help --server" ;;
                *)        printf '%s\n' "-h --help" ;;
            esac
            ;;
        server)
            case "$sub" in
                "") printf '%s\n' "-h --help --relay --modules" ;;
                *)  printf '%s\n' "-h --help" ;;
            esac
            ;;
        service)
            case "$sub" in
                install) printf '%s\n' "-h --help --boot --no-start --force --print" ;;
                logs)    printf '%s\n' "-h --help -f --follow -n --lines" ;;
                run)     printf '%s\n' "-h --help --root" ;;
                *)       printf '%s\n' "-h --help" ;;
            esac
            ;;
        tools|mcp|install|config)
            printf '%s\n' "-h --help"
            ;;
    esac
}

# Return the nested subcommands for a top-level command (empty if none).
__ai_subcommands_for() {
    case "$1" in
        sessions)  printf '%s\n' "list running" ;;
        knowledge) printf '%s\n' "build list forget sync query search show links doc symbol shell" ;;
        localize)  printf '%s\n' "status check ignore revert export extract inject translate" ;;
        memory)    printf '%s\n' "list search show forget restore conflicts consolidate" ;;
        models)    printf '%s\n' "list generate status load unload" ;;
        tools)     printf '%s\n' "create" ;;
        mcp)       printf '%s\n' "list enable disable" ;;
        server)    printf '%s\n' "totp-setup frontend fallback" ;;
        service)   printf '%s\n' "install status start stop restart enable disable uninstall logs run" ;;
        config)    printf '%s\n' "reset" ;;
    esac
}

_ai_completion() {
    local cur prev words cword
    _init_completion || return

    COMPREPLY=()

    local commands="agent voice image sprite sessions ps knowledge localize memory models tools mcp server service install config"
    local cmd="" sub="" sub_list=""
    local i w skip=0

    # Locate the active command and (if applicable) nested subcommand.
    for (( i=1; i<cword; i++ )); do
        w="${words[i]}"
        if (( skip )); then
            skip=0
            continue
        fi
        if [[ "$w" == -* ]]; then
            # '-f' is a boolean flag (--follow) under 'ai service logs'.
            if [[ "$cmd" == "service" && "$sub" == "logs" && "$w" == "-f" ]]; then
                continue
            fi
            if __ai_opt_takes_value "$w"; then
                skip=1
            fi
            continue
        fi
        if [[ -z "$cmd" ]]; then
            cmd="$w"
            sub_list="$(__ai_subcommands_for "$cmd")"
        elif [[ -n "$sub_list" && -z "$sub" ]]; then
            sub="$w"
        fi
    done

    # 1. Option value completion (e.g. --model <TAB>, --type <TAB>).
    if __ai_complete_opt_value "$cmd" "$sub" "$prev" "$cur"; then
        return
    fi

    # 2. Flag completion when the current word starts with '-'.
    if [[ "$cur" == -* ]]; then
        COMPREPLY=( $(compgen -W "$(__ai_options_for "$cmd" "$sub")" -- "$cur") )
        return
    fi

    # 3. Top-level command completion.
    if [[ -z "$cmd" ]]; then
        COMPREPLY=( $(compgen -W "$commands" -- "$cur") )
        return
    fi

    # 4. Nested subcommand completion.
    if [[ -n "$sub_list" && -z "$sub" ]]; then
        COMPREPLY=( $(compgen -W "$sub_list" -- "$cur") )
        return
    fi

    # 5. Positional argument completion for specific subcommands.
    case "$cmd:$sub" in
        models:load|models:unload)
            COMPREPLY=( $(compgen -W "$(__ai_models)" -- "$cur") )
            return
            ;;
        knowledge:build)
            _filedir -d
            return
            ;;
        knowledge:list)
            COMPREPLY=( $(compgen -W "all" -- "$cur") )
            return
            ;;
        knowledge:show|knowledge:links|knowledge:doc|localize:ignore|localize:revert)
            _filedir
            return
            ;;
        server:frontend)
            if [[ "$prev" == "use" ]]; then
                COMPREPLY=( $(compgen -W "bundled" -- "$cur") )
            else
                COMPREPLY=( $(compgen -W "list use" -- "$cur") )
            fi
            return
            ;;
        server:fallback)
            if [[ "$prev" == "on" || "$prev" == "model" ]]; then
                COMPREPLY=( $(compgen -W "$(__ai_models)" -- "$cur") )
            else
                COMPREPLY=( $(compgen -W "status on off model" -- "$cur") )
            fi
            return
            ;;
    esac

    _filedir
}

complete -F _ai_completion ai
