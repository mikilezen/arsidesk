const fs = require('fs');
const path = require('path');

const backendBundleDir = path.resolve(__dirname, 'resources/backend');
const extraResources = [
  path.resolve(__dirname, '../../assets/brand/arsidesk.ico'),
];
if (fs.existsSync(backendBundleDir)) {
  extraResources.push(backendBundleDir);
}

module.exports = {
  packagerConfig: {
    icon: path.resolve(__dirname, '../../assets/brand/arsidesk'),
    extraResource: extraResources,
    ignore: [
      /^\/src\//,
      /^\/resources\//,
      /^\/forge\.config\.js$/,
      /^\/tsconfig\.json$/,
      /^\/vite\.config\.mts$/,
    ],
  },
  makers: [
    {
      name: '@electron-forge/maker-squirrel',
      config: {
        name: 'arsidesk',
        authors: 'ArsiDesk',
        description:
          'An autonomous AI agent that operates your Windows computer through the screen, with your permission on every sensitive step.',
        title: 'ArsiDesk',
        setupExe: 'ArsiDesk-Setup.exe',
        setupIcon: path.resolve(__dirname, '../../assets/brand/arsidesk.ico'),
        loadingGif: path.resolve(__dirname, '../../assets/brand/installer_loading.gif'),
        noMsi: true,
      },
    },
  ],
  publishers: [
    {
      name: '@electron-forge/publisher-github',
      config: {
        repository: { owner: 'mikilezen', name: 'arsidesk' },
        draft: false,
        prerelease: true,
      },
    },
  ],
};
