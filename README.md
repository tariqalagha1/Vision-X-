# HexStrike AI

A comprehensive AI-powered cybersecurity platform that integrates multiple security tools and provides intelligent analysis capabilities through a modern chat interface.

## Overview

HexStrike AI is an advanced cybersecurity framework that combines artificial intelligence with industry-standard security tools to provide automated vulnerability assessment, penetration testing, and security analysis. The platform features a user-friendly chat interface for interacting with AI agents and accessing powerful security capabilities.

## Features

### Core Capabilities
- **AI-Powered Security Analysis**: Intelligent vulnerability assessment and threat detection
- **Interactive Chat Interface**: Modern web-based interface for seamless interaction
- **Multi-Tool Integration**: Support for 150+ security tools and frameworks
- **Automated Penetration Testing**: Streamlined security testing workflows
- **Real-time Monitoring**: Continuous security monitoring and alerting
- **Intelligent Error Recovery**: Advanced error handling and recovery systems

### Integrated Security Tools
- **Network Security**: Nmap, Masscan, Zmap
- **Web Application Testing**: Burp Suite, OWASP ZAP, Nikto
- **Binary Analysis**: Ghidra, Radare2, IDA Pro
- **Forensics**: Volatility, Autopsy, Sleuth Kit
- **Exploitation**: Metasploit, Empire, Cobalt Strike
- **And many more...

## Architecture

```
┌─────────────────┐    ┌──────────────────┐    ┌─────────────────┐
│   Chat Interface │────│  HexStrike Server │────│  Security Tools │
│   (Frontend)     │    │   (Backend)      │    │   Integration   │
└─────────────────┘    └──────────────────┘    └─────────────────┘
         │                        │                        │
         │                        │                        │
    ┌────▼────┐              ┌────▼────┐              ┌────▼────┐
    │   UI    │              │   MCP   │              │  Tools  │
    │ Components│              │ Protocol│              │ Manager │
    └─────────┘              └─────────┘              └─────────┘
```

## Installation

### Prerequisites
- Python 3.8 or higher
- Node.js (for development)
- Git

### Quick Start

1. **Clone the repository**
   ```bash
   git clone https://github.com/your-org/hexstrike-ai.git
   cd hexstrike-ai
   ```

2. **Install Python dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Start the backend server**
   ```bash
   python hexstrike_server.py
   ```

4. **Launch the chat interface**
   ```bash
   cd chat-interface
   python -m http.server 8080
   ```

5. **Access the application**
   Open your browser and navigate to `http://localhost:8080`

## Usage

### Basic Commands

```bash
# Start the main server
python hexstrike_server.py --port 8000

# Run with debug mode
python hexstrike_server.py --debug

# Start MCP server
python hexstrike_mcp.py --host localhost --port 3000

# View help
python hexstrike_server.py --help
```

### Chat Interface

The chat interface provides an intuitive way to interact with HexStrike AI:

1. **Authentication**: Secure login system with user management
2. **AI Conversations**: Natural language interaction with security AI
3. **Tool Integration**: Direct access to security tools through chat
4. **Real-time Results**: Live updates and streaming responses
5. **Error Handling**: Intelligent error recovery and user guidance

## Configuration

### Server Configuration

Edit the configuration in `hexstrike_server.py`:

```python
# Server settings
HOST = '0.0.0.0'
PORT = 8000
DEBUG = False

# Security settings
AUTH_REQUIRED = True
API_KEY_REQUIRED = True
```

### MCP Configuration

Configure the MCP server in `hexstrike-ai-mcp.json`:

```json
{
  "mcpServers": {
    "hexstrike-ai": {
      "command": "python",
      "args": ["hexstrike_mcp.py"]
    }
  }
}
```

## Development

### Project Structure

```
hexstrike-ai/
├── chat-interface/          # Frontend web interface
│   ├── index.html          # Main HTML file
│   ├── script.js           # JavaScript functionality
│   ├── styles.css          # CSS styling
│   └── app.js              # Application logic
├── hexstrike_server.py     # Main backend server
├── hexstrike_mcp.py        # MCP protocol implementation
├── requirements.txt        # Python dependencies
├── assets/                 # Static assets and documentation
└── README.md              # This file
```

### Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## Security Considerations

- **Authentication**: All endpoints require proper authentication
- **Input Validation**: Comprehensive input sanitization and validation
- **Secure Communication**: HTTPS/TLS encryption for all communications
- **Access Control**: Role-based access control (RBAC) implementation
- **Audit Logging**: Comprehensive logging of all security operations

## Troubleshooting

### Common Issues

1. **Module Not Found Errors**
   ```bash
   pip install -r requirements.txt
   ```

2. **Server Won't Start**
   - Check if port is already in use
   - Verify Python version compatibility
   - Review error logs for specific issues

3. **Chat Interface Not Loading**
   - Ensure backend server is running
   - Check browser console for JavaScript errors
   - Verify network connectivity

### Debug Mode

Run the server in debug mode for detailed logging:

```bash
python hexstrike_server.py --debug
```

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Support

For support and questions:
- Create an issue on GitHub
- Contact the development team
- Check the documentation in the `assets/` directory

## Acknowledgments

- Security community for tool integrations
- Open source contributors
- AI/ML research community

---

**HexStrike AI** - Empowering cybersecurity through artificial intelligence.