# da-harness

| Folder | Contents |
| --- | --- |
| [`harness/`](harness/README.md) | The reusable part: measure automation, model graph, design rules and checks, Power BI MCP server, Desktop auto-reload |
| [`examples/bao-cao-mau/`](examples/bao-cao-mau/README.md) | Sample project: two reports, their settings and generated output |

## Use It in Another Project

```powershell
python harness\init_project.py "D:\Project\<project>" --report-name "<report name>"
```

See [`harness/README.md`](harness/README.md) for settings and commands.
