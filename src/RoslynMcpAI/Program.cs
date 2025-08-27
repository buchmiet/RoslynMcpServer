using System;
using System.Diagnostics;
using System.IO;
using System.Text.Json;
using System.Threading;
using System.Threading.Tasks;
using Microsoft.Extensions.Logging;

namespace RoslynMcpServer.AIFriendly
{
    /// <summary>
    /// Wrapper przyjazny dla AI - deterministyczny, bez interakcji
    /// </summary>
    public class RoslynMcpAI
    {
        private Process? _process;
        private StreamWriter? _stdin;
        private StreamReader? _stdout;
        private int _requestId = 0;
        
        public async Task<string> ExecuteCommandAsync(string command, params string[] args)
        {
            // Parse command and execute appropriate tool
            return command.ToLower() switch
            {
                "start" => await StartServerAsync(args[0]),
                "load" => await LoadProjectAsync(args[0]),
                "type" => await GetTypeInfoAsync(args[0], args.Length > 1 ? int.Parse(args[1]) : 100),
                "refs" => await FindReferencesAsync(args[0]),
                "symbol" => await DescribeSymbolAsync(args[0]),
                "def" => await GotoDefinitionAsync(args[0]),
                "deps" => await GetDependenciesAsync(args[0], args.Length > 1 ? int.Parse(args[1]) : 1),
                "tree" => await GetInheritanceAsync(args[0], args.Length > 1 ? args[1] : "both"),
                "impl" => await GetImplementationsAsync(args[0]),
                "test" => await TestFormattingAsync(),
                _ => JsonSerializer.Serialize(new { error = "Unknown command: " + command })
            };
        }

        private async Task<string> StartServerAsync(string serverPath)
        {
            try
            {
                _process = new Process
                {
                    StartInfo = new ProcessStartInfo
                    {
                        FileName = "dotnet",
                        Arguments = serverPath,
                        RedirectStandardInput = true,
                        RedirectStandardOutput = true,
                        RedirectStandardError = true,
                        UseShellExecute = false,
                        CreateNoWindow = true
                    }
                };

                _process.Start();
                _stdin = _process.StandardInput;
                _stdout = _process.StandardOutput;
                
                // Consume stderr to avoid blocking
                _ = Task.Run(async () => {
                    while (!_process.StandardError.EndOfStream)
                        await _process.StandardError.ReadLineAsync();
                });

                // Initialize with timeout and cancellation
                var initId = ++_requestId;
                var initRequest = JsonSerializer.Serialize(new
                {
                    jsonrpc = "2.0",
                    method = "initialize",
                    @params = new
                    {
                        protocolVersion = "2025-06-18",
                        capabilities = new { },
                        clientInfo = new { name = "AI", version = "1.0" }
                    },
                    id = initId
                });

                await _stdin.WriteLineAsync(initRequest);
                
                // Read lines until we find the matching id with 15s timeout
                using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(15));
                string response = null;
                while (!cts.Token.IsCancellationRequested)
                {
                    var line = await _stdout.ReadLineAsync(cts.Token);
                    if (line != null)
                    {
                        try
                        {
                            var responseObj = JsonSerializer.Deserialize<JsonElement>(line);
                            if (responseObj.TryGetProperty("id", out var idProp) && 
                                idProp.TryGetInt32(out var responseId) && 
                                responseId == initId)
                            {
                                response = line;
                                break;
                            }
                        }
                        catch { /* ignore malformed JSON */ }
                    }
                }
                
                return JsonSerializer.Serialize(new { 
                    status = "started", 
                    initialized = response?.Contains("\"result\"") ?? false 
                });
            }
            catch (Exception ex)
            {
                return JsonSerializer.Serialize(new { error = ex.Message });
            }
        }

        private async Task<string> LoadProjectAsync(string projectPath)
        {
            var request = JsonSerializer.Serialize(new
            {
                jsonrpc = "2.0",
                method = "tools/call",
                @params = new
                {
                    name = "load_project",
                    arguments = new { path = projectPath }
                },
                id = ++_requestId
            });

            await _stdin!.WriteLineAsync(request);
            var response = await _stdout!.ReadLineAsync();
            return ExtractResult(response);
        }

        private async Task<string> GetTypeInfoAsync(string typeName, int pageSize)
        {
            var request = JsonSerializer.Serialize(new
            {
                jsonrpc = "2.0",
                method = "tools/call",
                @params = new
                {
                    name = "get_type_info",
                    arguments = new 
                    { 
                        fullyQualifiedName = typeName,
                        pageSize = pageSize
                    }
                },
                id = ++_requestId
            });

            await _stdin!.WriteLineAsync(request);
            var response = await _stdout!.ReadLineAsync();
            return ExtractResult(response);
        }

        private async Task<string> FindReferencesAsync(string symbolName)
        {
            var request = JsonSerializer.Serialize(new
            {
                jsonrpc = "2.0",
                method = "tools/call",
                @params = new
                {
                    name = "find_references",
                    arguments = new { fullyQualifiedName = symbolName }
                },
                id = ++_requestId
            });

            await _stdin!.WriteLineAsync(request);
            var response = await _stdout!.ReadLineAsync();
            return ExtractResult(response);
        }

        private async Task<string> GetDependenciesAsync(string methodName, int depth)
        {
            var request = JsonSerializer.Serialize(new
            {
                jsonrpc = "2.0",
                method = "tools/call",
                @params = new
                {
                    name = "get_method_dependencies",
                    arguments = new 
                    { 
                        fullyQualifiedName = methodName,
                        depth = depth,
                        includeCallers = true
                    }
                },
                id = ++_requestId
            });

            await _stdin!.WriteLineAsync(request);
            var response = await _stdout!.ReadLineAsync();
            return ExtractResult(response);
        }

        // Reszta metod podobnie...

        private string ExtractResult(string? response)
        {
            if (string.IsNullOrEmpty(response)) 
                return JsonSerializer.Serialize(new { error = "No response" });

            try
            {
                var json = JsonDocument.Parse(response);
                if (json.RootElement.TryGetProperty("result", out var result))
                {
                    // Prefer structuredContent if exists
                    if (result.TryGetProperty("structuredContent", out var structured))
                    {
                        return structured.GetRawText();
                    }
                    
                    if (result.TryGetProperty("content", out var content))
                    {
                        var text = content[0].GetProperty("text").GetString();
                        if (text != null)
                        {
                            // Check if text is valid JSON and print as-is if so
                            try
                            {
                                JsonDocument.Parse(text);
                                return text;
                            }
                            catch
                            {
                                // Not valid JSON, return as string
                                return text;
                            }
                        }
                    }
                }
                return response;
            }
            catch
            {
                return response ?? "{}";
            }
        }

        private async Task<string> DescribeSymbolAsync(string symbol) => 
            await CallToolAsync("describe_symbol", new { fullyQualifiedName = symbol });
        
        private async Task<string> GotoDefinitionAsync(string symbol) => 
            await CallToolAsync("goto_definition", new { fullyQualifiedName = symbol });
        
        private async Task<string> GetInheritanceAsync(string type, string direction) => 
            await CallToolAsync("get_inheritance_tree", new { fullyQualifiedName = type, direction });
        
        private async Task<string> GetImplementationsAsync(string interfaceName) => 
            await CallToolAsync("get_all_implementations", new { fullyQualifiedName = interfaceName });
        
        private async Task<string> TestFormattingAsync() => 
            await CallToolAsync("test_symbol_formatting", new { });

        private async Task<string> CallToolAsync(string toolName, object arguments)
        {
            var request = JsonSerializer.Serialize(new
            {
                jsonrpc = "2.0",
                method = "tools/call",
                @params = new { name = toolName, arguments },
                id = ++_requestId
            });

            await _stdin!.WriteLineAsync(request);
            var response = await _stdout!.ReadLineAsync();
            return ExtractResult(response);
        }

        public void Dispose()
        {
            try
            {
                // Try graceful shutdown first
                _stdin?.Close();
                if (_process != null && !_process.HasExited)
                {
                    _process.WaitForExit(500);
                    if (!_process.HasExited)
                    {
                        _process.Kill();
                    }
                }
            }
            catch { /* ignore disposal errors */ }
            finally
            {
                _stdin?.Dispose();
                _stdout?.Dispose();
                _process?.Dispose();
            }
        }
    }

    /// <summary>
    /// CLI wrapper dla AI - jedno wywołanie, jeden wynik
    /// </summary>
    public class Program
    {
        public static async Task<int> Main(string[] args)
        {
            if (args.Length < 2)
            {
                Console.WriteLine(JsonSerializer.Serialize(new
                {
                    error = "Usage: roslyn-ai <command> <args>",
                    commands = new[]
                    {
                        "start <server-path>",
                        "load <project-path>",
                        "type <type-name> [page-size]",
                        "refs <symbol-name>",
                        "symbol <symbol-name>",
                        "def <symbol-name>",
                        "deps <method-name> [depth]",
                        "tree <type-name> [direction]",
                        "impl <interface-name>",
                        "test"
                    }
                }));
                return 1;
            }

            var ai = new RoslynMcpAI();
            try
            {
                var result = await ai.ExecuteCommandAsync(args[0], args[1..]);
                Console.WriteLine(result);
                return 0;
            }
            catch (Exception ex)
            {
                Console.WriteLine(JsonSerializer.Serialize(new { error = ex.Message }));
                return 1;
            }
            finally
            {
                ai.Dispose();
            }
        }
    }
}