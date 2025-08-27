#!/usr/bin/env python3
"""
Python demo using RoslynMCP class
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'tools', 'ai'))

from roslyn_mcp_ai import RoslynMCP
import json

def main():
    project_path = sys.argv[1] if len(sys.argv) > 1 else "/path/to/your/project.csproj"
    
    # Use RoslynMCP class to load project and call get_type_info
    with RoslynMCP() as mcp:
        # Load project
        load_result = mcp.load_project(project_path)
        if not load_result.success:
            print(json.dumps({"error": f"Failed to load project: {load_result.error}"}))
            return 1
        
        print(json.dumps({"status": "Project loaded successfully"}))
        
        # Get type info for System.String
        type_result = mcp.get_type_info("System.String")
        if type_result.success:
            print(json.dumps({"type_info": type_result.data}, indent=2))
        else:
            print(json.dumps({"error": f"Failed to get type info: {type_result.error}"}))
            return 1
    
    return 0

if __name__ == "__main__":
    sys.exit(main())