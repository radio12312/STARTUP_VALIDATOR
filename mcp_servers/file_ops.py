"""
File Operations MCP Server

Provides sandboxed file operations within the workspace directory.
Supports read, write, list, search, mkdir, and delete operations.
"""

import os
import glob
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional
from dataclasses import dataclass

from .base import MCPServer


@dataclass
class FileInfo:
    path: str
    name: str
    size: int
    is_directory: bool
    modified_time: float
    extension: str = ""


class FileOpsServer(MCPServer):
    """MCP Server for sandboxed file operations."""
    
    def __init__(
        self,
        host: str = "localhost",
        port: int = 8103,
        workspace_root: str = "./workspace"
    ):
        self.workspace_root = Path(workspace_root).resolve()
        self.workspace_root.mkdir(parents=True, exist_ok=True)
        
        super().__init__(
            name="file_ops",
            version="1.0.0",
            host=host,
            port=port,
            description=f"Sandboxed file operations in {self.workspace_root}"
        )
    
    def _resolve_path(self, path: str) -> Path:
        """Resolve and validate path is within workspace."""
        # Handle relative paths
        if path.startswith("./") or path.startswith(".\\"):
            path = path[2:]
        
        requested_path = (self.workspace_root / path).resolve()
        
        # Security check: ensure path is within workspace
        try:
            requested_path.relative_to(self.workspace_root)
        except ValueError:
            raise ValueError(f"Path traversal attempt blocked: {path}")
        
        return requested_path
    
    def _get_file_info(self, path: Path) -> FileInfo:
        """Get file information."""
        stat = path.stat()
        return FileInfo(
            path=str(path.relative_to(self.workspace_root)),
            name=path.name,
            size=stat.st_size,
            is_directory=path.is_dir(),
            modified_time=stat.st_mtime,
            extension=path.suffix.lower() if path.is_file() else ""
        )
    
    def setup_tools(self):
        """Register file operation tools."""
        
        @self.register_tool(
            name="read",
            description="Read file contents",
            input_schema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path relative to workspace"},
                    "encoding": {"type": "string", "default": "utf-8", "description": "File encoding"},
                    "max_size": {"type": "integer", "default": 1048576, "description": "Max file size in bytes (1MB default)"}
                },
                "required": ["path"]
            }
        )
        def read(path: str, encoding: str = "utf-8", max_size: int = 1048576) -> Dict[str, Any]:
            return self._read(path, encoding, max_size)
        
        @self.register_tool(
            name="write",
            description="Write content to a file",
            input_schema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path relative to workspace"},
                    "content": {"type": "string", "description": "Content to write"},
                    "encoding": {"type": "string", "default": "utf-8", "description": "File encoding"},
                    "create_dirs": {"type": "boolean", "default": True, "description": "Create parent directories if needed"}
                },
                "required": ["path", "content"]
            }
        )
        def write(path: str, content: str, encoding: str = "utf-8", create_dirs: bool = True) -> Dict[str, Any]:
            return self._write(path, content, encoding, create_dirs)
        
        @self.register_tool(
            name="list",
            description="List directory contents",
            input_schema={
                "type": "object",
                "properties": {
                    "directory": {"type": "string", "default": ".", "description": "Directory path relative to workspace"},
                    "recursive": {"type": "boolean", "default": False, "description": "List recursively"},
                    "pattern": {"type": "string", "description": "Glob pattern to filter (e.g., *.py)"}
                }
            }
        )
        def list_files(directory: str = ".", recursive: bool = False, pattern: str = None) -> Dict[str, Any]:
            return self._list(directory, recursive, pattern)
        
        @self.register_tool(
            name="search",
            description="Search for files matching a pattern",
            input_schema={
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "description": "Glob pattern (e.g., **/*.py)"},
                    "directory": {"type": "string", "default": ".", "description": "Directory to search in"}
                },
                "required": ["pattern"]
            }
        )
        def search(pattern: str, directory: str = ".") -> Dict[str, Any]:
            return self._search(pattern, directory)
        
        @self.register_tool(
            name="mkdir",
            description="Create directory",
            input_schema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Directory path relative to workspace"},
                    "parents": {"type": "boolean", "default": True, "description": "Create parent directories"}
                },
                "required": ["path"]
            }
        )
        def mkdir(path: str, parents: bool = True) -> Dict[str, Any]:
            return self._mkdir(path, parents)
        
        @self.register_tool(
            name="delete",
            description="Delete file or directory",
            input_schema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path to delete relative to workspace"},
                    "recursive": {"type": "boolean", "default": False, "description": "Delete directory recursively"}
                },
                "required": ["path"]
            }
        )
        def delete(path: str, recursive: bool = False) -> Dict[str, Any]:
            return self._delete(path, recursive)
        
        @self.register_tool(
            name="copy",
            description="Copy file or directory",
            input_schema={
                "type": "object",
                "properties": {
                    "src": {"type": "string", "description": "Source path relative to workspace"},
                    "dst": {"type": "string", "description": "Destination path relative to workspace"},
                    "overwrite": {"type": "boolean", "default": False, "description": "Overwrite if exists"}
                },
                "required": ["src", "dst"]
            }
        )
        def copy(src: str, dst: str, overwrite: bool = False) -> Dict[str, Any]:
            return self._copy(src, dst, overwrite)
        
        @self.register_tool(
            name="move",
            description="Move/rename file or directory",
            input_schema={
                "type": "object",
                "properties": {
                    "src": {"type": "string", "description": "Source path relative to workspace"},
                    "dst": {"type": "string", "description": "Destination path relative to workspace"},
                    "overwrite": {"type": "boolean", "default": False, "description": "Overwrite if exists"}
                },
                "required": ["src", "dst"]
            }
        )
        def move(src: str, dst: str, overwrite: bool = False) -> Dict[str, Any]:
            return self._move(src, dst, overwrite)
        
        @self.register_tool(
            name="exists",
            description="Check if path exists",
            input_schema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path to check relative to workspace"}
                },
                "required": ["path"]
            }
        )
        def exists(path: str) -> Dict[str, Any]:
            return self._exists(path)
        
        @self.register_tool(
            name="stat",
            description="Get file/directory statistics",
            input_schema={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Path relative to workspace"}
                },
                "required": ["path"]
            }
        )
        def stat(path: str) -> Dict[str, Any]:
            return self._stat(path)
    
    def setup_resources(self):
        """Register resources."""
        
        @self.register_resource(
            uri="file-ops://workspace/root",
            name="Workspace Root",
            description="Workspace root directory path",
            mime_type="text/plain"
        )
        def workspace_root() -> str:
            return str(self.workspace_root)
        
        @self.register_resource(
            uri="file-ops://workspace/tree",
            name="Workspace Tree",
            description="Full workspace directory tree",
            mime_type="application/json"
        )
        def workspace_tree() -> Dict[str, Any]:
            return self._get_tree(".")
    
    def setup_prompts(self):
        """Register prompts."""
        
        @self.register_prompt(
            name="file_operations_guide",
            description="Guide for common file operations",
            arguments=[]
        )
        def file_operations_guide() -> List[Dict[str, str]]:
            return [
                {"role": "user", "content": "List all Python files in the workspace"},
                {"role": "user", "content": "Create a new directory structure for a project"},
                {"role": "user", "content": "Read the configuration file"},
                {"role": "user", "content": "Search for all markdown files"}
            ]
    
    # Core file operation methods
    def _read(self, path: str, encoding: str = "utf-8", max_size: int = 1048576) -> Dict[str, Any]:
        """Read file contents."""
        file_path = self._resolve_path(path)
        
        if not file_path.exists():
            raise ValueError(f"File not found: {path}")
        
        if not file_path.is_file():
            raise ValueError(f"Path is not a file: {path}")
        
        if file_path.stat().st_size > max_size:
            raise ValueError(f"File too large: {file_path.stat().st_size} bytes (max: {max_size})")
        
        try:
            content = file_path.read_text(encoding=encoding)
            return {
                "path": path,
                "content": content,
                "size": len(content),
                "encoding": encoding
            }
        except UnicodeDecodeError:
            # Try reading as binary
            content = file_path.read_bytes()
            return {
                "path": path,
                "content": content.hex(),
                "size": len(content),
                "encoding": "binary (hex)"
            }
    
    def _write(self, path: str, content: str, encoding: str = "utf-8", create_dirs: bool = True) -> Dict[str, Any]:
        """Write content to file."""
        file_path = self._resolve_path(path)
        
        # Check if file existed BEFORE writing
        file_existed = file_path.exists()
        
        if create_dirs:
            file_path.parent.mkdir(parents=True, exist_ok=True)
        
        file_path.write_text(content, encoding=encoding)
        
        return {
            "path": path,
            "size": len(content.encode(encoding)),
            "created": not file_existed,
            "message": f"Written {len(content)} characters to {path}"
        }
    
    def _list(self, directory: str = ".", recursive: bool = False, pattern: str = None) -> Dict[str, Any]:
        """List directory contents."""
        dir_path = self._resolve_path(directory)
        
        if not dir_path.exists():
            raise ValueError(f"Directory not found: {directory}")
        
        if not dir_path.is_dir():
            raise ValueError(f"Path is not a directory: {directory}")
        
        files = []
        
        if recursive:
            if pattern:
                for file_path in dir_path.rglob(pattern):
                    files.append(self._get_file_info(file_path))
            else:
                for file_path in dir_path.rglob("*"):
                    files.append(self._get_file_info(file_path))
        else:
            if pattern:
                for file_path in dir_path.glob(pattern):
                    files.append(self._get_file_info(file_path))
            else:
                for file_path in dir_path.iterdir():
                    files.append(self._get_file_info(file_path))
        
        # Sort: directories first, then files, both alphabetically
        files.sort(key=lambda f: (not f.is_directory, f.name.lower()))
        
        return {
            "directory": directory,
            "count": len(files),
            "files": [
                {
                    "path": f.path,
                    "name": f.name,
                    "size": f.size,
                    "is_directory": f.is_directory,
                    "modified_time": f.modified_time,
                    "extension": f.extension
                }
                for f in files
            ]
        }
    
    def _search(self, pattern: str, directory: str = ".") -> Dict[str, Any]:
        """Search for files matching pattern."""
        dir_path = self._resolve_path(directory)
        
        if not dir_path.exists():
            raise ValueError(f"Directory not found: {directory}")
        
        matches = []
        for file_path in dir_path.rglob(pattern):
            if file_path.is_file():
                matches.append(self._get_file_info(file_path))
        
        matches.sort(key=lambda f: f.path)
        
        return {
            "pattern": pattern,
            "directory": directory,
            "count": len(matches),
            "matches": [
                {
                    "path": m.path,
                    "name": m.name,
                    "size": m.size,
                    "modified_time": m.modified_time,
                    "extension": m.extension
                }
                for m in matches
            ]
        }
    
    def _mkdir(self, path: str, parents: bool = True) -> Dict[str, Any]:
        """Create directory."""
        dir_path = self._resolve_path(path)
        
        if dir_path.exists():
            if dir_path.is_dir():
                return {"path": path, "created": False, "message": "Directory already exists"}
            else:
                raise ValueError(f"Path exists but is not a directory: {path}")
        
        dir_path.mkdir(parents=parents, exist_ok=True)
        
        return {
            "path": path,
            "created": True,
            "message": f"Created directory: {path}"
        }
    
    def _delete(self, path: str, recursive: bool = False) -> Dict[str, Any]:
        """Delete file or directory."""
        target_path = self._resolve_path(path)
        
        if not target_path.exists():
            raise ValueError(f"Path not found: {path}")
        
        if target_path.is_dir():
            if recursive:
                shutil.rmtree(target_path)
            else:
                # Only delete if empty
                try:
                    target_path.rmdir()
                except OSError:
                    raise ValueError(f"Directory not empty: {path}. Use recursive=true to force delete.")
        else:
            target_path.unlink()
        
        return {
            "path": path,
            "deleted": True,
            "message": f"Deleted: {path}"
        }
    
    def _copy(self, src: str, dst: str, overwrite: bool = False) -> Dict[str, Any]:
        """Copy file or directory."""
        src_path = self._resolve_path(src)
        dst_path = self._resolve_path(dst)
        
        if not src_path.exists():
            raise ValueError(f"Source not found: {src}")
        
        if dst_path.exists() and not overwrite:
            raise ValueError(f"Destination exists: {dst}. Use overwrite=true to replace.")
        
        if src_path.is_dir():
            if dst_path.exists():
                shutil.rmtree(dst_path)
            shutil.copytree(src_path, dst_path)
        else:
            dst_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_path, dst_path)
        
        return {
            "src": src,
            "dst": dst,
            "copied": True,
            "message": f"Copied {src} to {dst}"
        }
    
    def _move(self, src: str, dst: str, overwrite: bool = False) -> Dict[str, Any]:
        """Move/rename file or directory."""
        src_path = self._resolve_path(src)
        dst_path = self._resolve_path(dst)
        
        if not src_path.exists():
            raise ValueError(f"Source not found: {src}")
        
        if dst_path.exists() and not overwrite:
            raise ValueError(f"Destination exists: {dst}. Use overwrite=true to replace.")
        
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        
        if dst_path.exists():
            if dst_path.is_dir():
                shutil.rmtree(dst_path)
            else:
                dst_path.unlink()
        
        shutil.move(str(src_path), str(dst_path))
        
        return {
            "src": src,
            "dst": dst,
            "moved": True,
            "message": f"Moved {src} to {dst}"
        }
    
    def _exists(self, path: str) -> Dict[str, Any]:
        """Check if path exists."""
        target_path = self._resolve_path(path)
        exists = target_path.exists()
        
        return {
            "path": path,
            "exists": exists,
            "is_file": target_path.is_file() if exists else False,
            "is_directory": target_path.is_dir() if exists else False
        }
    
    def _stat(self, path: str) -> Dict[str, Any]:
        """Get file/directory statistics."""
        target_path = self._resolve_path(path)
        
        if not target_path.exists():
            raise ValueError(f"Path not found: {path}")
        
        info = self._get_file_info(target_path)
        
        return {
            "path": info.path,
            "name": info.name,
            "size": info.size,
            "is_file": not info.is_directory,
            "is_directory": info.is_directory,
            "modified_time": info.modified_time,
            "extension": info.extension,
            "absolute_path": str(target_path)
        }
    
    def _get_tree(self, directory: str = ".") -> Dict[str, Any]:
        """Get directory tree structure."""
        dir_path = self._resolve_path(directory)
        
        def build_tree(path: Path) -> Dict[str, Any]:
            if path.is_file():
                return {
                    "name": path.name,
                    "type": "file",
                    "size": path.stat().st_size
                }
            else:
                children = {}
                try:
                    for child in sorted(path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
                        children[child.name] = build_tree(child)
                except PermissionError:
                    pass
                return {
                    "name": path.name,
                    "type": "directory",
                    "children": children
                }
        
        return build_tree(dir_path)


# Module-level app for uvicorn module:app startup
file_ops_server = FileOpsServer()
app = file_ops_server.app