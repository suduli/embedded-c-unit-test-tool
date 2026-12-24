/* baseline: 50 */
int grade(int score)
{
    if (score > 89) {
        return 4;
    } else if (score > 74) {
        return 3;
    } else if (score > 39) {
        return 2;
    }
    return 1;
}
