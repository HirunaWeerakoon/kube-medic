# Image pull error

Keywords: ImagePullBackOff, ErrImagePull, InvalidImageName, pull, manifest

The node cannot download the container image.

## Check
- Is the image name and tag spelled correctly?
- Does the tag exist in the registry?
- Does the node have permission to pull from a private registry?

## Fix
Correct the image in the Deployment. For ECR, give the node role pull access.