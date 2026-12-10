# 基础冒泡排序
def bubble_sort(arr):
    n = len(arr)
    for i in range(n):
        # 每一轮把最大的"浮"到后面
        for j in range(0, n - i - 1):
            if arr[j] > arr[j + 1]:
                # 交换
                arr[j], arr[j + 1] = arr[j + 1], arr[j]
    return arr


# 优化版：如果一轮没有交换，说明已经有序，直接退出
def bubble_sort_optimized(arr):
    n = len(arr)
    for i in range(n):
        swapped = False
        for j in range(0, n - i - 1):
            if arr[j] > arr[j + 1]:
                arr[j], arr[j + 1] = arr[j + 1], arr[j]
                swapped = True
        if not swapped:
            break
    return arr


# 测试
if __name__ == "__main__":
    data = [64, 34, 25, 12, 22, 11, 90]
    bubble_sort(data)
    print("排序结果：", data)
