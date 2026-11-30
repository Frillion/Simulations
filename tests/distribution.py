import numpy as np
import matplotlib
matplotlib.use("QtAgg")
import matplotlib.pyplot as plt 

plt.style.use('_mpl-gallery')

x = np.random.default_rng().exponential(10,10000)
y = [0,5,10,15,20,25,30]
print(x.mean(),np.percentile(x,[5,50,95]))

x = np.random.default_rng().exponential(20,10000)
print(x.mean(),np.percentile(x,[5,50,95]))

plt.hist(x)
plt.show()
