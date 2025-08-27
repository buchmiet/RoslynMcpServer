#!/bin/bash

# Roslyn MCP Server - AI-Friendly Wrapper
# Deterministyczne API dla AI - bez interakcji, bez menu, tylko JSON

# IMPORTANT: Replace <YOUR_ROSLYN_MCP_PATH> with your actual installation path
SERVER_PATH="<YOUR_ROSLYN_MCP_PATH>/RoslynMcpServer/src/RoslynMcpServer/bin/Release/net9.0/RoslynMcpServer.dll"
PIPE_DIR="/tmp/roslyn_mcp_$$"
REQUEST_ID=0

# Ensure cleanup on exit
cleanup() {
    if [ -d "$PIPE_DIR" ]; then
        if [ ! -z "$SERVER_PID" ]; then
            kill $SERVER_PID 2>/dev/null
        fi
        rm -rf "$PIPE_DIR"
    fi
}
trap cleanup EXIT

# Initialize server
init_server() {
    mkdir -p "$PIPE_DIR"
    mkfifo "$PIPE_DIR/in" "$PIPE_DIR/out"
    
    # Start server in background, ensure stderr is discarded
    dotnet "$SERVER_PATH" < "$PIPE_DIR/in" > "$PIPE_DIR/out" 2>/dev/null &
    SERVER_PID=$!
    
    # Keep pipes open
    exec 3>"$PIPE_DIR/in"
    exec 4<"$PIPE_DIR/out"
    
    # Initialize protocol
    REQUEST_ID=$((REQUEST_ID + 1))
    echo '{"jsonrpc":"2.0","method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"AI","version":"1.0"}},"id":'$REQUEST_ID'}' >&3
    
    # Read init response
    IFS= read -t 15 response <&4
    
    if [ -z "$response" ]; then
        echo '{"error":"Server initialization failed"}'
        exit 1
    fi
    
    # Send initialized notification (required by MCP protocol)
    echo '{"jsonrpc":"2.0","method":"initialized","params":{}}' >&3
}

# Send request and get response
send_request() {
    local request="$1"
    local timeout="${2:-15}"  # Optional timeout parameter, default 15s
    REQUEST_ID=$((REQUEST_ID + 1))
    
    # Add request ID using jq for correctness
    request=$(jq -c --argjson id $REQUEST_ID '.id=$id' <<< "$request")
    
    echo "$request" >&3
    
    # Read response with timeout and ID matching
    local response=""
    local line
    local max_iterations=$(( timeout * 2 ))  # 0.5s per iteration
    local iterations=0
    
    # Loop until timeout, reading responses and matching ID
    while [ $iterations -lt $max_iterations ]; do
        if IFS= read -t 0.5 line <&4; then
            # Check if this response matches our request ID
            if echo "$line" | jq -e "select(.id == $REQUEST_ID)" >/dev/null 2>&1; then
                response="$line"
                break
            fi
        fi
        iterations=$(( iterations + 1 ))
    done
    
    if [ -z "$response" ]; then
        echo '{"error":"Timeout waiting for response","id":'$REQUEST_ID'}'
        exit 1
    else
        # Pipe server response through jq -c to ensure single line JSON
        response=$(echo "$response" | jq -c . 2>/dev/null || echo "$response")
        # Extract structured content or parse text content
        if echo "$response" | jq -e '.result.structuredContent' >/dev/null 2>&1; then
            # Use structured content if available
            echo "$response" | jq -c '.result.structuredContent'
        elif echo "$response" | jq -e '.result.content[0].text' >/dev/null 2>&1; then
            # Parse text content as JSON (handle unicode escapes)
            text_content=$(echo "$response" | jq -r '.result.content[0].text')
            # Decode unicode escapes and parse as JSON
            echo "$text_content" | sed 's/u0022/"/g; s/\\n/\n/g' | jq -c . 2>/dev/null || echo "{\"error\":\"$text_content\"}"
        elif echo "$response" | jq -e '.result.isError' >/dev/null 2>&1; then
            # Extract error from content
            echo "$response" | jq -r '.result.content[0].text' | sed 's/u0022/"/g; s/\\n/\n/g' | jq -c . 2>/dev/null || echo '{"error":"Unknown error"}'
        else
            # Return as-is (likely an error)
            echo "$response"
        fi
        # Exit non-zero on error JSON
        if echo "$response" | jq -e '.error or .result.isError' >/dev/null 2>&1; then
            exit 1
        fi
    fi
}

# Tool functions - AI-friendly, single command execution
load_project() {
    local path="$1"
    if [ ! -f "$path" ]; then
        echo '{"error":"File not found: '"$path"'"}'
        return 1
    fi
    
    send_request "$(jq -nc --arg path "$path" '{"jsonrpc":"2.0","method":"tools/call","params":{"name":"load_project","arguments":{"path":$path}}}')" 60
}

get_type_info() {
    local type_name="$1"
    local page_size="${2:-200}"
    send_request "$(jq -nc --arg name "$type_name" --argjson size "$page_size" '{"jsonrpc":"2.0","method":"tools/call","params":{"name":"get_type_info","arguments":{"fullyQualifiedName":$name,"pageSize":$size}}}')"
}

find_references() {
    local symbol="$1"
    send_request "$(jq -nc --arg sym "$symbol" '{"jsonrpc":"2.0","method":"tools/call","params":{"name":"find_references","arguments":{"fullyQualifiedName":$sym}}}')"
}

describe_symbol() {
    local symbol="$1"
    send_request "$(jq -nc --arg sym "$symbol" '{"jsonrpc":"2.0","method":"tools/call","params":{"name":"describe_symbol","arguments":{"fullyQualifiedName":$sym}}}')"
}

goto_definition() {
    local symbol="$1"
    send_request "$(jq -nc --arg sym "$symbol" '{"jsonrpc":"2.0","method":"tools/call","params":{"name":"goto_definition","arguments":{"fullyQualifiedName":$sym}}}')"
}

get_dependencies() {
    local method="$1"
    local depth="${2:-1}"
    local include_callers="${3:-true}"
    send_request "$(jq -nc --arg meth "$method" --argjson depth "$depth" --argjson callers "$include_callers" '{"jsonrpc":"2.0","method":"tools/call","params":{"name":"get_method_dependencies","arguments":{"fullyQualifiedName":$meth,"depth":$depth,"includeCallers":$callers}}}')"
}

get_inheritance() {
    local type="$1"
    local direction="${2:-both}"
    send_request "$(jq -nc --arg typ "$type" --arg dir "$direction" '{"jsonrpc":"2.0","method":"tools/call","params":{"name":"get_inheritance_tree","arguments":{"fullyQualifiedName":$typ,"direction":$dir}}}')"
}

get_implementations() {
    local interface="$1"
    send_request "$(jq -nc --arg iface "$interface" '{"jsonrpc":"2.0","method":"tools/call","params":{"name":"get_all_implementations","arguments":{"fullyQualifiedName":$iface,"includeDerivedInterfaces":true}}}')"
}

test_formatting() {
    send_request '{"jsonrpc":"2.0","method":"tools/call","params":{"name":"test_symbol_formatting","arguments":{}}}'
}

# Batch execution - process multiple commands from stdin or file
batch_execute() {
    local input="${1:-/dev/stdin}"
    
    while IFS= read -r line; do
        if [ -z "$line" ] || [[ "$line" == \#* ]]; then
            continue
        fi
        
        # Parse command and args - preserve rest of line as args
        cmd="${line%% *}"
        args="${line#* }"
        
        case "$cmd" in
            load) load_project $args ;;
            type) get_type_info $args ;;
            refs) find_references $args ;;
            symbol) describe_symbol $args ;;
            def) goto_definition $args ;;
            deps) get_dependencies $args ;;
            tree) get_inheritance $args ;;
            impl) get_implementations $args ;;
            test) test_formatting ;;
            sleep) sleep $args ;;
            *) echo '{"error":"Unknown command: '$cmd'"}' ;;
        esac
    done < "$input"
}

# Main execution
case "${1:-}" in
    # Single command mode
    --load)
        init_server
        load_project "$2"
        ;;
    --type)
        init_server
        get_type_info "$2" "${3:-200}"
        ;;
    --refs)
        init_server
        find_references "$2"
        ;;
    --symbol)
        init_server
        describe_symbol "$2"
        ;;
    --def)
        init_server
        goto_definition "$2"
        ;;
    --deps)
        init_server
        get_dependencies "$2" "${3:-1}" "${4:-true}"
        ;;
    --tree)
        init_server
        get_inheritance "$2" "${3:-both}"
        ;;
    --impl)
        init_server
        get_implementations "$2"
        ;;
    --test)
        init_server
        test_formatting
        ;;
    
    # Batch mode - read commands from file or stdin
    --batch)
        init_server
        batch_execute "${2:-/dev/stdin}"
        ;;
    
    # Full session - load project and run command
    --session)
        init_server
        load_project "$2"
        shift 2
        case "$1" in
            type) get_type_info "$2" "${3:-200}" ;;
            refs) find_references "$2" ;;
            symbol) describe_symbol "$2" ;;
            def) goto_definition "$2" ;;
            deps) get_dependencies "$2" "${3:-1}" "${4:-true}" ;;
            tree) get_inheritance "$2" "${3:-both}" ;;
            impl) get_implementations "$2" ;;
            test) test_formatting ;;
            *) echo '{"error":"Unknown command: '$1'"}' ;;
        esac
        ;;
    
    # Help
    --help|*)
        cat << EOF
{
  "usage": "roslyn-ai.sh [OPTIONS]",
  "description": "AI-friendly wrapper for Roslyn MCP Server",
  "options": {
    "--load <project>": "Load project/solution",
    "--type <name> [pageSize]": "Get type information",
    "--refs <symbol>": "Find all references",
    "--symbol <name>": "Describe symbol",
    "--def <symbol>": "Go to definition",
    "--deps <method> [depth] [includeCallers]": "Get method dependencies",
    "--tree <type> [direction]": "Get inheritance tree",
    "--impl <interface>": "Get all implementations",
    "--test": "Test symbol formatting",
    "--batch [file]": "Execute commands from file or stdin",
    "--session <project> <command> [args]": "Load project and run command"
  },
  "batch_format": [
    "load /path/to/project.csproj",
    "type System.String 10",
    "refs MyClass",
    "sleep 1",
    "deps MyMethod 2"
  ],
  "examples": [
    "roslyn-ai.sh --load /tmp/test.csproj",
    "roslyn-ai.sh --type System.String 20",
    "roslyn-ai.sh --session /tmp/test.csproj type System.String",
    "echo 'load /tmp/test.csproj\\ntype System.String' | roslyn-ai.sh --batch"
  ]
}
EOF
        [ -z "$1" ] && exit 1
        ;;
esac