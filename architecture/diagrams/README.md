# Architecture Diagrams

This directory contains Mermaid diagram source files for the AI Feature Engineering architecture documentation.

## Diagrams

### System Context

**File**: `system-context.mmd`

Shows the AI Feature Engineering system boundaries and external actors (users, LLM providers, database).

### Agent Workflow

**File**: `agent-workflow.mmd`

Illustrates the sequential flow of data through the five specialized agents from API request to final response.

### Database ER Diagram

**File**: `database-er.mmd`

Entity-relationship diagram showing the star schema with dimension tables (markets, customers, merchants, products) and the fact table (transactions).

## Viewing Diagrams

### In GitHub

GitHub automatically renders Mermaid diagrams in markdown files. Simply view the architecture documentation pages.

### Locally

**Option 1: Mermaid CLI**
```bash
npm install -g @mermaid-js/mermaid-cli
mmdc -i system-context.mmd -o system-context.png
```

**Option 2: Mermaid Live Editor**
1. Visit https://mermaid.live
2. Copy diagram code
3. View/export rendered diagram

**Option 3: VS Code Extension**
- Install "Markdown Preview Mermaid Support" extension
- Preview markdown files with embedded diagrams

## Diagram Standards

Following the [Architecture Definition Standard](https://github.com/your-org/standards/blob/main/meta/architecture-definition.md):

### Color Scheme

| Component Type | Color | Hex Code |
|---------------|-------|----------|
| Frontend | Blue | #2196F3 |
| Backend/API | Green | #4CAF50 |
| Database | Orange | #FF9800 |
| External Services | Purple | #9C27B0 |
| Security/Auth | Red | #F44336 |

### Naming Conventions

- Files: `kebab-case.mmd` (e.g., `system-context.mmd`)
- Node labels: Clear, concise descriptions
- Relationships: Explicit, labeled edges

## Embedding in Documentation

To embed a diagram in a markdown document:

````markdown
```mermaid
graph TB
    A[Start] --> B[End]
```
````

## Updating Diagrams

When updating architecture diagrams:

1. Edit the `.mmd` source file
2. Test rendering in Mermaid Live Editor
3. Update related documentation if needed
4. Increment architecture version in `ARCHITECTURE_CHANGELOG.md`
5. Commit changes with descriptive message

---

*Part of the AI Feature Engineering Architecture Documentation*
