'''按既有动作协议构造模型提示。'''

def build_prompt(human: str, observation: str, source: str, action_library: str) -> str:
    '''组合输出格式、动作库、观察及人工输入。'''
    return (
        'ResponseFormat:\n'
        'Return only one ```json code block containing JSON Lines, '
        'with 1 to 16 actions, one JSON object per line. '
        'Each object must contain exactly "name" and "input". '
        'The name must be an action name from AtomicActionLibrary. '
        'The input must be a string encoding one JSON object that conforms to '
        'that action input_schema; for parameterless actions use the string "{}". '
        'Do not return a JSON array, extra fields, executable code, '
        'multiple code blocks, or any text outside the code block.\n'
        f'AtomicActionLibrary:\n{action_library}\n'
        f'Observation source: {source}\nObservation: {observation}\n'
        f'HumanInput: {human}'
        )
