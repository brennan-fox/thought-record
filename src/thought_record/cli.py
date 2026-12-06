import typer

app = typer.Typer()


@app.callback()
def main() -> None:
    """thought-record — a personal CLI journal for CBT-style thought records."""
