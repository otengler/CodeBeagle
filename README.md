# CodeBeagle
A tool to search source code based on a full text index.

CodeBeagle allows you to quickly find all occurrences of a search term inside source code files. It can handle large projects with thousands of files with a very good performance. To do so it creates a full text index of the desired source files. Because it is tolerant to whitespace its search syntax works great for searching source code. The search results are displayed in a source viewer with customizable syntax highlighting. It runs without installation and leaves you in full control when to update the index. Advanced features are the support of multiple search locations, extensible context menus and custom search scripts which allow to automate sequences of searches.

AI agents are supported too! You can accelerate the code search performed by your agents by giving them access to specific CodeBeagle indexes.
Get instant results instead of waiting for your agent to finish a `grep` or `find` call.

Change log can be found here: ![CHANGES](/CHANGES)

Download here: https://github.com/otengler/CodeBeagle/releases/latest

Visual Studio C++ runtime (x64) is a prerequisite on Windows. Fetch it from here if needed: https://aka.ms/vc14/vc_redist.x64.exe

On Windows you can either use the portable ZIP (unpack and run) or the `CodeBeagle.Windows.<version>.msi` installer, which installs to `Program Files`, adds a Start Menu entry and registers in Add/Remove Programs. MSI installations can update themselves: when a newer version is available they download its MSI and start the installation, closing CodeBeagle while it runs.

# Features
- Lightning fast code search
- Indexes multiple directories, lets you choose file extensions to index
- AI agent support accelerates your agentic tasks. Supports:
  - MCP server (Claude, ChatGTP, Cursor, ...)
  - PI Coding agent
- Search in file content or for file name
- Search indexed and not indexed locations
- Source viewer with customizable syntax highlighting
- Tabbed searching
- Bookmark support
- Custom search scripts allow to automate search tasks
- Supports ANSI,UTF8 and UTF16
- Dark theme

# Screenshots

![main-light](/../screenshots/screenshots/main-light.png?raw=true "Main windows (light theme)")

![settings](/../screenshots/screenshots/settings.png?raw=true "Settings")

![options](/../screenshots/screenshots/options.png?raw=true "Options")

![main-dark](/../screenshots/screenshots/main-dark.png?raw=true "Main windows (dark theme)")

![options](/../screenshots/screenshots/ai-options.png?raw=true "AI options")


