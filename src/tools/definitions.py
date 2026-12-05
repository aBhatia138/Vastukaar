LIST_DIRECTORY_TOOL = {
    "type": "function",
    "function": {
        "name": "list_directory",
        "description": (
            "List the files and subdirectories inside "
            "the repository workspace. Use this tool "
            "to explore the repository structure. "
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "relative_path": {
                    "type": "string",
                        "description": (
                            "List the immediate files and subdirectories inside "
                            "a specified directory in the repository workspace. "
                            "This operation is non-recursive. Use it when you need "
                            "to inspect one particular directory. For a recursive "
                            "workspace inventory or exact file and directory counts, "
                            "use inventory_workspace instead."
                        ),
                    }
                },
                "required": [],
                "additionalProperties": False
            }
        }
    }

READ_FILE_TOOL = {
    "type": "function",
    "function": {
        "name": "read_file",
        "description": (
            "Read the text content of a file "
            "within the repository workspace. "
            "Use this tool when you need to inspect "
            "the source code or configuration. "
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "relative_path": {
                    "type": "string",
                    "description": (
                        "Path of the file relative to the "
                        "repository root. "
                    )
                }
            },
            "required": ["relative_path"],
            "additionalProperties": False
        }
    }
}

SEARCH_FILES_TOOL = {
    "type": "function",
    "function": {
        "name": "search_files",
        "description": (
            "Search text files recursively within the "
            "given repository for a specified text or "
            "code fragment. This search is case-insensitive. "
            "Returns matching file paths, line numbers and "
            "matching lines. "
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": (
                        "Text or code fragment to search for. "
                    )
                },
                "relative_path": {
                    "type": "string",
                    "description": (
                        "Directory to search, relative to the "
                        "repository root. Defaults to '.'."
                    )
                },
                "max_results": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 500,
                    "description": (
                        "Maximum number of matching lines "
                        "to return. Defaults to 100. "
                    )
                }
            },
            "required": ["query"],
            "additionalProperties": False
        }
    }
}

WRITE_FILE_TOOL = {
    "type": "function",
    "function": {
        "name": "write_file",
        "description": (
            "Create or overwrite a text file inside the "
            "repository workspace. Use this tool to implement "
            "or modify source code and other project files. "
            "The path must be relative to the repository root. "
            "Do not use this tool to access files outside the "
            "workspace or sensitive files."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "relative_path": {
                    "type": "string",
                    "description": (
                        "Path of the file relative to the "
                        "repository root. "
                    )
                },
                "content": {
                    "type": "string",
                    "description": (
                        "Complete text content to write "
                        "to the file. "
                    )
                }
            },
            "required": [
                "relative_path",
                "content"
            ],
            "additionalProperties": False 
        }
    }
}

INVENTORY_WORKSPACE_TOOL = {
    "type": "function",
    "function": {
        "name": "inventory_workspace",
        "description": (
            "Recursively inventory the repository workspace without "
            "following symbolic links. Returns bounded lists of accessible "
            "file paths, subdirectory paths, and symbolic links, together "
            "with counts and traversal errors. Generated directories and "
            "sensitive files are excluded. "
            "The workspace root is included in directory_count but not "
            "in the directories list. "
            "total_entries equals file_count + directory_count. "
            "Symbolic links are counted separately in symlink_count "
            "and are excluded from total_entries. "
            "Counts describe the successfully inspected portions of the "
            "workspace. If complete is false, traversal or inspection "
            "errors occurred and counts may be partial. "
            "The returned path lists are bounded by max_entries. "
            "truncated indicates that some discovered paths were omitted. "
            "error_count reports the total number of encountered errors. "
            "errors contains at most 100 error details. "
            "errors_truncated indicates that additional error details "
            "were omitted from the response. "
            "Always inspect complete, truncated, and errors_truncated "
            "before describing the inventory as complete. "
            "Use this tool for recursive workspace inventories and counts."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "max_entries": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 1000,
                    "description": (
                        "Maximum number of file, directory, and symbolic-link "
                        "paths to return. Defaults to 200 and can be set "
                        "between 1 and 1000. "
                        "Counts are calculated across the accessible "
                        "workspace regardless of this limit, unless "
                        "filesystem errors prevent complete traversal. "
                        "The workspace root is included in directory_count "
                        "but not in the directories list. "
                        "total_entries equals file_count + directory_count, "
                        "including the workspace root. "
                        "Symbolic links are counted separately and excluded "
                        "from total_entries. "
                        "Check complete for traversal errors and truncated "
                        "for omitted paths."
                    )
                }
            },
            "required": [],
            "additionalProperties": False
        }
    }
}

TOOLS = [
    LIST_DIRECTORY_TOOL,
    READ_FILE_TOOL,
    SEARCH_FILES_TOOL,
    WRITE_FILE_TOOL,
    INVENTORY_WORKSPACE_TOOL
]