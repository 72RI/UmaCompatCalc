"""Background worker thread for search calculation."""

from PySide6.QtCore import QThread, Signal

class SearchWorker(QThread):
    """SearchWorker Class"""
    finished_search = Signal(list)
    error_occurred = Signal(str)

    def __init__(
        self,
        searcher,
        root_character,
        partial_nodes,
        allow_duplicates,
        domain_nodes,
        max_per_parent,
        max_results
    ):
        """__init__ function"""
        super().__init__()
        self.searcher = searcher
        self.root_character = root_character
        self.partial_nodes = partial_nodes
        self.allow_duplicates = allow_duplicates
        self.domain_nodes = domain_nodes
        self.max_per_parent = max_per_parent
        self.max_results = max_results

    def run(self):
        """run function"""
        try:
            results = self.searcher.search_puzzle_path(
                self.root_character,
                self.partial_nodes,
                self.allow_duplicates,
                domain_nodes=self.domain_nodes,
                max_per_parent=self.max_per_parent,
                max_results=self.max_results
            )
            self.finished_search.emit(results)
        except Exception as e: # pylint: disable=broad-exception-caught
            self.error_occurred.emit(str(e))
