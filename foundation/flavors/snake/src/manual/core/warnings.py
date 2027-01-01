
class ManualSyntaxWarning(Warning):
    def __init__(self, warnCode: int=1, filePath: str='', atLine: int=0, message: str='A suspicious syntax was found.'):
        """A Manual warning. Raised when there is a syntax worth alerting to."""
        self.warnCode = f'A{warnCode}'
        self.filePath = filePath
        self.atLine = atLine
        super().__init__(f'CODE {self.warnCode}, {message}')