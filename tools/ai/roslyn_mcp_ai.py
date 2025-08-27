#!/usr/bin/env python3
"""
Roslyn MCP Server - AI-Friendly Python Wrapper
Designed for deterministic, non-interactive use by AI systems
"""

import json
import subprocess
import time
from typing import Dict, Any, Optional, List
from dataclasses import dataclass
from pathlib import Path

@dataclass
class RoslynResult:
    """Structured result from Roslyn MCP Server"""
    success: bool
    data: Any
    error: Optional[str] = None
    raw: Optional[str] = None

class RoslynMCP:
    """
    AI-friendly wrapper for Roslyn MCP Server
    
    Usage:
        mcp = RoslynMCP()
        mcp.start()
        mcp.load_project("/path/to/project.csproj")
        result = mcp.get_type_info("System.String")
        print(result.data)
        mcp.stop()
    """
    
    def __init__(self, server_path: str = None):
        # IMPORTANT: Replace <YOUR_ROSLYN_MCP_PATH> with your actual installation path
        self.server_path = server_path or "<YOUR_ROSLYN_MCP_PATH>/RoslynMcpServer/src/RoslynMcpServer/bin/Release/net9.0/RoslynMcpServer.dll"
        self.process = None
        self.request_id = 0
        self.initialized = False
        self.project_loaded = False
        
    def start(self) -> RoslynResult:
        """Start the server and initialize protocol"""
        try:
            self.process = subprocess.Popen(
                ["dotnet", self.server_path],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                bufsize=0
            )
            
            # Initialize protocol with explicit id and wait for matching response
            init_id = self.request_id + 1
            response = self._send_request({
                "jsonrpc": "2.0",
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": "AI-Python", "version": "1.0"}
                }
            }, timeout=15)
            
            # Check if process died early
            if self.process.poll() is not None:
                return RoslynResult(success=False, data=None, error="Server process exited early")
            
            self.initialized = True
            return RoslynResult(success=True, data={"status": "initialized"})
            
        except Exception as e:
            return RoslynResult(success=False, data=None, error=str(e))
    
    def load_project(self, project_path: str) -> RoslynResult:
        """Load a .csproj or .sln file"""
        if not Path(project_path).exists():
            return RoslynResult(success=False, data=None, error=f"File not found: {project_path}")
        
        result = self._call_tool("load_project", {"path": project_path})
        if result.success:
            self.project_loaded = True
        return result
    
    def get_type_info(self, type_name: str, page_size: int = 200) -> RoslynResult:
        """Get detailed information about a type"""
        return self._call_tool("get_type_info", {
            "fullyQualifiedName": type_name,
            "pageSize": page_size
        })
    
    def find_references(self, symbol: str) -> RoslynResult:
        """Find all references to a symbol"""
        return self._call_tool("find_references", {
            "fullyQualifiedName": symbol
        })
    
    def describe_symbol(self, symbol: str) -> RoslynResult:
        """Get detailed information about a symbol"""
        return self._call_tool("describe_symbol", {
            "fullyQualifiedName": symbol
        })
    
    def goto_definition(self, symbol: str) -> RoslynResult:
        """Find the definition of a symbol"""
        return self._call_tool("goto_definition", {
            "fullyQualifiedName": symbol
        })
    
    def get_method_dependencies(self, method: str, depth: int = 1, include_callers: bool = True) -> RoslynResult:
        """Analyze method dependencies"""
        return self._call_tool("get_method_dependencies", {
            "fullyQualifiedName": method,
            "depth": depth,
            "includeCallers": include_callers
        })
    
    def get_inheritance_tree(self, type_name: str, direction: str = "both") -> RoslynResult:
        """Get inheritance hierarchy"""
        return self._call_tool("get_inheritance_tree", {
            "fullyQualifiedName": type_name,
            "direction": direction
        })
    
    def get_implementations(self, interface_name: str) -> RoslynResult:
        """Find all implementations of an interface"""
        return self._call_tool("get_all_implementations", {
            "fullyQualifiedName": interface_name,
            "includeDerivedInterfaces": True
        })
    
    def test_formatting(self) -> RoslynResult:
        """Test symbol formatting"""
        return self._call_tool("test_symbol_formatting", {})
    
    def batch_execute(self, commands: List[Dict[str, Any]]) -> List[RoslynResult]:
        """
        Execute multiple commands in sequence
        
        Example:
            commands = [
                {"action": "load", "args": {"path": "/path/to/project.csproj"}},
                {"action": "type", "args": {"name": "System.String"}},
                {"action": "refs", "args": {"symbol": "MyClass"}}
            ]
        """
        results = []
        
        for cmd in commands:
            action = cmd.get("action")
            args = cmd.get("args", {})
            
            if action == "load":
                result = self.load_project(args.get("path"))
            elif action == "type":
                result = self.get_type_info(args.get("name"), args.get("pageSize", 200))
            elif action == "refs":
                result = self.find_references(args.get("symbol"))
            elif action == "symbol":
                result = self.describe_symbol(args.get("symbol"))
            elif action == "def":
                result = self.goto_definition(args.get("symbol"))
            elif action == "deps":
                result = self.get_method_dependencies(
                    args.get("method"),
                    args.get("depth", 1),
                    args.get("includeCallers", True)
                )
            elif action == "tree":
                result = self.get_inheritance_tree(
                    args.get("type"),
                    args.get("direction", "both")
                )
            elif action == "impl":
                result = self.get_implementations(args.get("interface"))
            elif action == "test":
                result = self.test_formatting()
            elif action == "sleep":
                time.sleep(args.get("seconds", 1))
                result = RoslynResult(success=True, data={"slept": args.get("seconds", 1)})
            else:
                result = RoslynResult(success=False, data=None, error=f"Unknown action: {action}")
            
            results.append(result)
        
        return results
    
    def _call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> RoslynResult:
        """Internal method to call a tool"""
        response = self._send_request({
            "jsonrpc": "2.0",
            "method": "tools/call",
            "params": {
                "name": tool_name,
                "arguments": arguments
            }
        })
        
        return self._parse_response(response)
    
    def _send_request(self, request: Dict[str, Any], timeout: Optional[float] = None) -> str:
        """Send request to server and get response with optional timeout"""
        self.request_id += 1
        request_id = self.request_id
        request["id"] = request_id
        
        request_json = json.dumps(request)
        self.process.stdin.write(request_json + "\n")
        self.process.stdin.flush()
        
        # Wait for response with matching id
        import select
        import time
        start_time = time.time()
        timeout = timeout or 10.0
        
        while time.time() - start_time < timeout:
            if self.process.poll() is not None:
                raise Exception("Server process died")
                
            ready, _, _ = select.select([self.process.stdout], [], [], 0.1)
            if ready:
                line = self.process.stdout.readline()
                if line:
                    try:
                        response_data = json.loads(line)
                        if response_data.get("id") == request_id:
                            return line
                    except json.JSONDecodeError:
                        continue
        
        raise Exception(f"Timeout waiting for response to request {request_id}")
    
    def _parse_response(self, response: str) -> RoslynResult:
        """Parse server response into structured result"""
        try:
            data = json.loads(response)
            
            if "error" in data:
                return RoslynResult(
                    success=False,
                    data=None,
                    error=data["error"].get("message", "Unknown error"),
                    raw=response
                )
            
            if "result" in data:
                result = data["result"]
                
                # Extract content if present
                if isinstance(result, dict) and "content" in result:
                    content = result["content"]
                    if isinstance(content, list) and len(content) > 0:
                        text = content[0].get("text", "{}")
                        try:
                            parsed = json.loads(text)
                            return RoslynResult(success=True, data=parsed, raw=response)
                        except:
                            return RoslynResult(success=True, data=text, raw=response)
                
                return RoslynResult(success=True, data=result, raw=response)
            
            return RoslynResult(success=False, data=None, error="No result in response", raw=response)
            
        except json.JSONDecodeError as e:
            return RoslynResult(success=False, data=None, error=f"JSON parse error: {e}", raw=response)
    
    def stop(self):
        """Stop the server"""
        if self.process:
            self.process.terminate()
            self.process.wait()
            self.process = None

    def __enter__(self):
        """Context manager support"""
        self.start()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager cleanup"""
        self.stop()


def main():
    """
    CLI interface for AI-friendly operations
    """
    import sys
    import argparse
    
    parser = argparse.ArgumentParser(description="AI-friendly Roslyn MCP wrapper")
    parser.add_argument("--server", help="Path to RoslynMcpServer.dll")
    parser.add_argument("--project", required=True, help="Project to load")
    parser.add_argument("--command", required=True, choices=[
        "type", "refs", "symbol", "def", "deps", "tree", "impl", "test"
    ])
    parser.add_argument("--target", help="Target symbol/type/method")
    parser.add_argument("--depth", type=int, default=1, help="Depth for dependencies")
    parser.add_argument("--page-size", type=int, default=200, help="Page size for results")
    parser.add_argument("--direction", default="both", choices=["both", "ancestors", "descendants"])
    parser.add_argument("--json", action="store_true", help="Output raw JSON")
    parser.add_argument("--raw", action="store_true", help="Print the raw NDJSON line (not re-serialized)")
    
    args = parser.parse_args()
    
    # Execute command
    with RoslynMCP(args.server) as mcp:
        # Load project
        result = mcp.load_project(args.project)
        if not result.success:
            print(json.dumps({"error": result.error}))
            sys.exit(1)
        
        # Execute requested command
        if args.command == "type":
            result = mcp.get_type_info(args.target, args.page_size)
        elif args.command == "refs":
            result = mcp.find_references(args.target)
        elif args.command == "symbol":
            result = mcp.describe_symbol(args.target)
        elif args.command == "def":
            result = mcp.goto_definition(args.target)
        elif args.command == "deps":
            result = mcp.get_method_dependencies(args.target, args.depth)
        elif args.command == "tree":
            result = mcp.get_inheritance_tree(args.target, args.direction)
        elif args.command == "impl":
            result = mcp.get_implementations(args.target)
        elif args.command == "test":
            result = mcp.test_formatting()
        
        # Output result
        if args.raw and result.raw:
            print(result.raw.strip())
        elif args.json and result.raw:
            print(result.raw.strip())
        else:
            print(json.dumps(result.data, indent=2))
        
        sys.exit(0 if result.success else 1)


if __name__ == "__main__":
    main()